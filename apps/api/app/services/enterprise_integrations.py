"""Real provider verification for Business Integrations and Omnichannel Connectors.

No integration is ever marked 'connected' unless live credential verification
against the provider API or SMTP server succeeds.
"""

import smtplib
import httpx

INTEGRATION_CATALOG: list[dict] = [
    {"provider": "google_workspace", "label": "Google Workspace", "auth_type": "oauth2", "category": "productivity", "requires_external_oauth": True},
    {"provider": "gmail", "label": "Gmail", "auth_type": "oauth2", "category": "communication", "requires_external_oauth": True},
    {"provider": "google_calendar", "label": "Google Calendar", "auth_type": "oauth2", "category": "productivity", "requires_external_oauth": True},
    {"provider": "google_sheets", "label": "Google Sheets", "auth_type": "oauth2", "category": "data", "requires_external_oauth": True},
    {"provider": "google_drive", "label": "Google Drive", "auth_type": "oauth2", "category": "storage", "requires_external_oauth": True},
    {"provider": "microsoft_365", "label": "Microsoft 365", "auth_type": "oauth2", "category": "productivity", "requires_external_oauth": True},
    {"provider": "outlook", "label": "Outlook", "auth_type": "oauth2", "category": "communication", "requires_external_oauth": True},
    {"provider": "notion", "label": "Notion", "auth_type": "api_key", "category": "knowledge", "requires_external_oauth": False},
    {"provider": "slack", "label": "Slack", "auth_type": "api_key", "category": "communication", "requires_external_oauth": False},
    {"provider": "discord", "label": "Discord", "auth_type": "api_key", "category": "communication", "requires_external_oauth": False},
    {"provider": "hubspot", "label": "HubSpot", "auth_type": "api_key", "category": "crm", "requires_external_oauth": False},
    {"provider": "salesforce", "label": "Salesforce", "auth_type": "oauth2", "category": "crm", "requires_external_oauth": True},
    {"provider": "zoho_crm", "label": "Zoho CRM", "auth_type": "oauth2", "category": "crm", "requires_external_oauth": True},
    {"provider": "stripe", "label": "Stripe", "auth_type": "api_key", "category": "billing", "requires_external_oauth": False},
    {"provider": "shopify", "label": "Shopify", "auth_type": "api_key", "category": "ecommerce", "requires_external_oauth": False},
    {"provider": "wordpress", "label": "WordPress", "auth_type": "api_key", "category": "cms", "requires_external_oauth": False},
    {"provider": "zapier", "label": "Zapier Webhooks", "auth_type": "webhook", "category": "automation", "requires_external_oauth": False},
    {"provider": "make", "label": "Make Webhooks", "auth_type": "webhook", "category": "automation", "requires_external_oauth": False},
]


async def verify_integration_credentials(provider: str, creds: dict) -> tuple[bool, str, str]:
    """Verify credentials against the real external provider API.

    Returns (ok, account_label, error_message).
    """
    token = (creds.get("api_key") or creds.get("access_token") or "").strip()
    webhook_url = (creds.get("webhook_url") or "").strip()

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            if provider in ("google_workspace", "gmail", "google_calendar", "google_sheets", "google_drive"):
                if not token:
                    return False, "", "Google OAuth access token is required."
                resp = await client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code >= 400:
                    return False, "", f"Google OAuth rejected token (HTTP {resp.status_code})."
                info = resp.json()
                return True, str(info.get("email") or info.get("name") or "Google Account"), ""

            if provider in ("microsoft_365", "outlook"):
                if not token:
                    return False, "", "Microsoft Graph OAuth access token is required."
                resp = await client.get(
                    "https://graph.microsoft.com/v1.0/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code >= 400:
                    return False, "", f"Microsoft Graph rejected token (HTTP {resp.status_code})."
                info = resp.json()
                return True, str(info.get("mail") or info.get("userPrincipalName") or "Microsoft Account"), ""

            if provider == "notion":
                if not token:
                    return False, "", "Notion integration token is required."
                resp = await client.get(
                    "https://api.notion.com/v1/users/me",
                    headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28"},
                )
                if resp.status_code >= 400:
                    return False, "", f"Notion API rejected token (HTTP {resp.status_code})."
                return True, str(resp.json().get("name") or "Notion Workspace"), ""

            if provider == "slack":
                if not token:
                    return False, "", "Slack Bot OAuth token is required."
                resp = await client.post(
                    "https://slack.com/api/auth.test",
                    headers={"Authorization": f"Bearer {token}"},
                )
                data = resp.json()
                if not data.get("ok"):
                    return False, "", f"Slack auth.test failed: {data.get('error', 'unknown_error')}"
                return True, str(data.get("team") or data.get("user") or "Slack Workspace"), ""

            if provider == "discord":
                if not token:
                    return False, "", "Discord Bot token is required."
                resp = await client.get(
                    "https://discord.com/api/v10/users/@me",
                    headers={"Authorization": f"Bot {token}"},
                )
                if resp.status_code >= 400:
                    return False, "", f"Discord API rejected token (HTTP {resp.status_code})."
                return True, str(resp.json().get("username") or "Discord Bot"), ""

            if provider == "hubspot":
                if not token:
                    return False, "", "HubSpot private app token is required."
                resp = await client.get(
                    "https://api.hubapi.com/crm/v3/objects/contacts?limit=1",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code >= 400:
                    return False, "", f"HubSpot API rejected token (HTTP {resp.status_code})."
                return True, "HubSpot CRM", ""

            if provider == "stripe":
                if not token:
                    return False, "", "Stripe secret key is required."
                resp = await client.get(
                    "https://api.stripe.com/v1/account",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code >= 400:
                    return False, "", f"Stripe API rejected key (HTTP {resp.status_code})."
                info = resp.json()
                return True, str(info.get("email") or info.get("id") or "Stripe Account"), ""

            if provider == "shopify":
                shop = (creds.get("shop_domain") or "").strip().rstrip("/")
                if not shop or not token:
                    return False, "", "Shopify shop domain and access token are required."
                resp = await client.get(
                    f"https://{shop}/admin/api/2024-01/shop.json",
                    headers={"X-Shopify-Access-Token": token},
                )
                if resp.status_code >= 400:
                    return False, "", f"Shopify API rejected credentials (HTTP {resp.status_code})."
                return True, str((resp.json().get("shop") or {}).get("name") or shop), ""

            if provider == "wordpress":
                site_url = (creds.get("site_url") or "").strip().rstrip("/")
                if not site_url or not token:
                    return False, "", "WordPress site URL and application password/token are required."
                resp = await client.get(
                    f"{site_url}/wp-json/wp/v2/users/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code >= 400:
                    return False, "", f"WordPress REST API rejected credentials (HTTP {resp.status_code})."
                return True, str(resp.json().get("name") or site_url), ""

            if provider in ("salesforce", "zoho_crm"):
                instance_url = (creds.get("instance_url") or "").strip().rstrip("/")
                if not token or not instance_url:
                    return False, "", f"{provider} requires an OAuth access token and instance URL."
                resp = await client.get(instance_url, headers={"Authorization": f"Bearer {token}"})
                if resp.status_code >= 400:
                    return False, "", f"{provider} rejected token (HTTP {resp.status_code})."
                return True, instance_url, ""

            if provider in ("zapier", "make"):
                if not webhook_url.startswith(("http://", "https://")):
                    return False, "", "A valid http(s) webhook URL is required."
                resp = await client.post(webhook_url, json={"event": "reno.ping", "source": "RENO AI"})
                if resp.status_code >= 400:
                    return False, "", f"Webhook endpoint returned HTTP {resp.status_code}."
                return True, webhook_url[:80], ""

    except httpx.HTTPError as exc:
        return False, "", f"Network error reaching provider: {exc}"

    return False, "", f"Unsupported integration provider: {provider}"


async def verify_omnichannel_connector(channel_type: str, config: dict) -> tuple[bool, str]:
    """Verify an omnichannel connector (Email SMTP, Slack, MS Teams, Twilio SMS)."""
    try:
        if channel_type == "email":
            host = (config.get("smtp_host") or "").strip()
            port = int(config.get("smtp_port") or 587)
            username = (config.get("username") or "").strip()
            password = (config.get("password") or "").strip()
            if not host or not username or not password:
                return False, "SMTP host, username, and password are required."
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.starttls()
                server.login(username, password)
            return True, ""

        if channel_type == "slack":
            ok, _, err = await verify_integration_credentials("slack", {"api_key": config.get("bot_token", "")})
            return ok, err

        if channel_type == "teams":
            webhook_url = (config.get("webhook_url") or "").strip()
            if not webhook_url.startswith("https://"):
                return False, "Microsoft Teams incoming webhook URL must start with https://."
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(webhook_url, json={"text": "RENO AI Teams channel verified."})
            if resp.status_code >= 400:
                return False, f"Teams webhook returned HTTP {resp.status_code}."
            return True, ""

        if channel_type == "sms":
            sid = (config.get("account_sid") or "").strip()
            auth = (config.get("auth_token") or "").strip()
            if not sid or not auth:
                return False, "Twilio Account SID and Auth Token are required."
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"https://api.twilio.com/2010-04-01/Accounts/{sid}.json",
                    auth=(sid, auth),
                )
            if resp.status_code >= 400:
                return False, f"Twilio rejected credentials (HTTP {resp.status_code})."
            return True, ""
    except Exception as exc:
        return False, str(exc)

    return False, f"Unsupported channel type: {channel_type}"
