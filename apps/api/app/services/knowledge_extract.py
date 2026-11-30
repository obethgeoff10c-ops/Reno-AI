"""Document text extraction (PDF, DOCX, CSV, TXT, MD, JSON) and URL crawling."""

import csv
import html
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile

import httpx
from pypdf import PdfReader

_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_WS_RE = re.compile(r"\s+")

SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".txt", ".csv", ".md", ".json")


def extract_text_from_upload(filename: str, raw: bytes) -> str:
    """Extract readable text from an uploaded document."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw))
        return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
    if lower.endswith(".docx"):
        return _extract_docx(raw)
    if lower.endswith(".csv"):
        return _extract_csv(raw)
    if lower.endswith(".json"):
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace"))
            return json.dumps(parsed, indent=2, ensure_ascii=False)
        except ValueError:
            return raw.decode("utf-8", errors="replace").strip()
    return raw.decode("utf-8", errors="replace").strip()


def _extract_docx(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        if "word/document.xml" not in zf.namelist():
            return ""
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for p in root.iter():
        if p.tag.endswith("}p"):
            texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
            line = "".join(texts).strip()
            if line:
                paragraphs.append(line)
    return "\n\n".join(paragraphs)


def _extract_csv(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = [" | ".join(cell.strip() for cell in row if cell.strip()) for row in reader]
    return "\n".join(r for r in rows if r)


def html_to_text(raw_html: str) -> tuple[str, str]:
    """Return (title, plain_text) from an HTML document."""
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    title = html.unescape(_WS_RE.sub(" ", title_match.group(1)).strip()) if title_match else ""
    cleaned = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    cleaned = re.sub(r"</(p|div|li|h[1-6]|tr|br|section|article)>", "\n", cleaned, flags=re.IGNORECASE)
    stripped = _TAG_RE.sub(" ", cleaned)
    unescaped = html.unescape(stripped)
    lines = [_WS_RE.sub(" ", line).strip() for line in unescaped.splitlines()]
    text = "\n".join(line for line in lines if line)
    return title, text


async def crawl_url(url: str, *, max_chars: int = 120_000) -> tuple[str, str]:
    """Fetch a public HTTP/HTTPS URL and extract its title and readable text."""
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        resp = await client.get(url, headers={"User-Agent": "RenoAI-KnowledgeCrawler/1.0"})
        resp.raise_for_status()
    content_type = (resp.headers.get("content-type") or "").lower()
    if "html" in content_type or "<html" in resp.text[:500].lower():
        title, text = html_to_text(resp.text)
    else:
        title, text = "", resp.text.strip()
    return title or url, text[:max_chars]
