"""WhatsApp Watcher - Monitors WhatsApp Web for urgent messages."""

import os
import json
from pathlib import Path
from datetime import datetime

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

from .base_watcher import BaseWatcher


class WhatsAppWatcher(BaseWatcher):
    """Watches WhatsApp Web for messages with urgent keywords."""

    KEYWORDS = ["urgent", "asap", "invoice", "payment", "help", "deadline", "critical", "pricing", "quote"]

    def __init__(self, vault_path: str, session_path: str = None):
        super().__init__(vault_path, check_interval=30)
        self.session_path = Path(session_path or os.getenv("WHATSAPP_SESSION_PATH", "./whatsapp_session"))
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"
        self.processed_messages: set = set()

    def check_for_updates(self) -> list:
        if self.dry_run or not PLAYWRIGHT_AVAILABLE:
            return self._demo_check()

        messages = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch_persistent_context(
                    str(self.session_path), headless=True
                )
                page = browser.pages[0] if browser.pages else browser.new_page()
                page.goto("https://web.whatsapp.com")
                page.wait_for_selector('[data-testid="chat-list"]', timeout=30000)

                unread = page.query_selector_all('[aria-label*="unread"]')
                for chat in unread:
                    try:
                        text = chat.inner_text().lower()
                        contact = chat.query_selector("span[title]")
                        contact_name = contact.get_attribute("title") if contact else "Unknown"

                        if any(kw in text for kw in self.KEYWORDS):
                            msg_hash = hash(f"{contact_name}_{text[:50]}")
                            if msg_hash not in self.processed_messages:
                                messages.append({
                                    "contact": contact_name,
                                    "text": text,
                                    "hash": msg_hash,
                                    "keywords_found": [kw for kw in self.KEYWORDS if kw in text],
                                })
                                self.processed_messages.add(msg_hash)
                    except Exception as e:
                        self.logger.error(f"Error parsing chat: {e}")

                browser.close()
        except Exception as e:
            self.logger.error(f"WhatsApp error: {e}")

        return messages

    def _demo_check(self) -> list:
        """Demo mode - check for simulated WhatsApp messages."""
        demo_file = self.vault_path / "Inbox" / "demo_whatsapp.json"
        if demo_file.exists():
            try:
                messages = json.loads(demo_file.read_text(encoding="utf-8"))
                new_msgs = []
                for msg in messages:
                    msg_hash = hash(f"{msg.get('contact')}_{msg.get('text', '')[:50]}")
                    if msg_hash not in self.processed_messages:
                        msg["hash"] = msg_hash
                        new_msgs.append(msg)
                        self.processed_messages.add(msg_hash)
                return new_msgs
            except Exception:
                return []
        return []

    def create_action_file(self, message) -> Path:
        timestamp = datetime.now()
        contact = message.get("contact", "Unknown")
        safe_contact = "".join(c for c in contact if c.isalnum() or c in (" ", "_")).strip().replace(" ", "_")

        keywords_found = message.get("keywords_found", [])
        priority = "critical" if any(kw in ["urgent", "asap", "critical"] for kw in keywords_found) else "high"

        content = f"""---
type: whatsapp
source: whatsapp_web
contact: {contact}
received: {timestamp.isoformat()}
priority: {priority}
keywords: {', '.join(keywords_found)}
status: pending
---

## Message Content

**From:** {contact}
**Time:** {timestamp.strftime('%Y-%m-%d %H:%M:%S')}

{message.get('text', 'No content')}

## Detected Keywords
{', '.join(f'`{kw}`' for kw in keywords_found)}

## Suggested Actions
- [ ] Reply to {contact}
- [ ] Forward to relevant team member
- [ ] Create task from this message
- [ ] Archive after processing
"""
        filepath = self.needs_action / "whatsapp" / f"WA_{safe_contact}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content, encoding="utf-8")
        return filepath


if __name__ == "__main__":
    import sys
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    watcher = WhatsAppWatcher(vault)
    watcher.run()
