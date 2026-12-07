"""Builders for WhatsApp Cloud API interactive messages (reply buttons & list menus)."""


def build_reply_buttons(body_text: str, buttons: list[dict[str, str]], *, footer: str = "") -> dict:
    """Build a WhatsApp interactive reply-button payload (1 to 3 buttons, max 20 chars per title)."""
    if not buttons or len(buttons) > 3:
        raise ValueError("Reply buttons require between 1 and 3 buttons")
    formatted = []
    for idx, btn in enumerate(buttons):
        title = str(btn.get("title") or "").strip()[:20]
        btn_id = str(btn.get("id") or f"btn_{idx + 1}").strip()[:256]
        if not title:
            raise ValueError("Every button must have a title")
        formatted.append({"type": "reply", "reply": {"id": btn_id, "title": title}})
    interactive: dict = {
        "type": "button",
        "body": {"text": body_text.strip()[:1024]},
        "action": {"buttons": formatted},
    }
    if footer.strip():
        interactive["footer"] = {"text": footer.strip()[:60]}
    return {"type": "interactive", "interactive": interactive}


def build_list_menu(body_text: str, button_label: str, sections: list[dict], *, footer: str = "") -> dict:
    """Build a WhatsApp interactive list menu (up to 10 total rows)."""
    total_rows = sum(len(s.get("rows") or []) for s in sections)
    if total_rows == 0 or total_rows > 10:
        raise ValueError("List menu must contain between 1 and 10 rows")
    formatted_sections = []
    for section in sections:
        rows = []
        for idx, row in enumerate(section.get("rows") or []):
            title = str(row.get("title") or "").strip()[:24]
            if not title:
                raise ValueError("Every list row must have a title")
            entry = {
                "id": str(row.get("id") or f"row_{idx + 1}").strip()[:200],
                "title": title,
            }
            if row.get("description"):
                entry["description"] = str(row["description"]).strip()[:72]
            rows.append(entry)
        formatted_sections.append({"title": str(section.get("title") or "Options")[:24], "rows": rows})
    interactive: dict = {
        "type": "list",
        "body": {"text": body_text.strip()[:1024]},
        "action": {"button": button_label.strip()[:20] or "Select", "sections": formatted_sections},
    }
    if footer.strip():
        interactive["footer"] = {"text": footer.strip()[:60]}
    return {"type": "interactive", "interactive": interactive}
