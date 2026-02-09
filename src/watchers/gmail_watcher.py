"""Gmail Watcher - Monitors Gmail for unread important emails."""

import os
import base64
from pathlib import Path
from datetime import datetime

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    GMAIL_AVAILABLE = True
except ImportError:
    GMAIL_AVAILABLE = False

from .base_watcher import BaseWatcher

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class GmailWatcher(BaseWatcher):
    """Watches Gmail for unread important emails and creates action files."""

    def __init__(self, vault_path: str, credentials_path: str = None):
        super().__init__(vault_path, check_interval=120)
        self.credentials_path = credentials_path or os.getenv("GMAIL_CREDENTIALS_PATH", "credentials.json")
        self.token_path = os.getenv("GMAIL_TOKEN_PATH", "token.json")
        self.processed_ids: set = set()
        self.service = None
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"

        if GMAIL_AVAILABLE and not self.dry_run:
            self._authenticate()

    def _authenticate(self):
        creds = None
        if os.path.exists(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_path):
                    self.logger.warning("Gmail credentials not found. Running in demo mode.")
                    return
                flow = InstalledAppFlow.from_client_secrets_file(self.credentials_path, SCOPES)
                creds = flow.run_local_server(port=0)

            Path(self.token_path).write_text(creds.to_json())

        self.service = build("gmail", "v1", credentials=creds)
        self.logger.info("Gmail authenticated successfully")

    def check_for_updates(self) -> list:
        if self.dry_run or not self.service:
            return self._demo_check()

        try:
            results = (
                self.service.users()
                .messages()
                .list(userId="me", q="is:unread is:important", maxResults=10)
                .execute()
            )
            messages = results.get("messages", [])
            return [m for m in messages if m["id"] not in self.processed_ids]
        except Exception as e:
            self.logger.error(f"Gmail API error: {e}")
            return []

    def _demo_check(self) -> list:
        """Demo mode - simulates checking for emails."""
        demo_file = self.vault_path / "Inbox" / "demo_emails.json"
        if demo_file.exists():
            import json
            try:
                emails = json.loads(demo_file.read_text(encoding="utf-8"))
                new_emails = [e for e in emails if e.get("id") not in self.processed_ids]
                return new_emails
            except Exception:
                return []
        return []

    def create_action_file(self, message) -> Path:
        if self.dry_run or not self.service:
            return self._create_demo_action_file(message)

        msg = (
            self.service.users()
            .messages()
            .get(userId="me", id=message["id"], format="full")
            .execute()
        )

        headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
        snippet = msg.get("snippet", "")

        body = ""
        if "parts" in msg["payload"]:
            for part in msg["payload"]["parts"]:
                if part["mimeType"] == "text/plain" and "data" in part.get("body", {}):
                    body = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8")
                    break

        content = f"""---
type: email
source: gmail
from: {headers.get('From', 'Unknown')}
to: {headers.get('To', 'Unknown')}
subject: {headers.get('Subject', 'No Subject')}
date: {headers.get('Date', '')}
received: {datetime.now().isoformat()}
message_id: {message['id']}
priority: high
status: pending
---

## Email Content

{body or snippet}

## Suggested Actions
- [ ] Reply to sender
- [ ] Forward to relevant party
- [ ] Archive after processing
"""
        filepath = self.needs_action / "email" / f"EMAIL_{message['id'][:12]}_{datetime.now().strftime('%H%M%S')}.md"
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content, encoding="utf-8")
        self.processed_ids.add(message["id"])
        return filepath

    def _create_demo_action_file(self, message) -> Path:
        msg_id = message.get("id", datetime.now().strftime("%Y%m%d%H%M%S"))
        content = f"""---
type: email
source: gmail_demo
from: {message.get('from', 'demo@example.com')}
subject: {message.get('subject', 'Demo Email')}
received: {datetime.now().isoformat()}
message_id: {msg_id}
priority: {message.get('priority', 'normal')}
status: pending
---

## Email Content

{message.get('body', 'This is a demo email for testing.')}

## Suggested Actions
- [ ] Reply to sender
- [ ] Forward to relevant party
- [ ] Archive after processing
"""
        filepath = self.needs_action / "email" / f"EMAIL_{msg_id[:12]}_{datetime.now().strftime('%H%M%S')}.md"
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content, encoding="utf-8")
        self.processed_ids.add(msg_id)
        return filepath


if __name__ == "__main__":
    import sys
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    watcher = GmailWatcher(vault)
    watcher.run()
