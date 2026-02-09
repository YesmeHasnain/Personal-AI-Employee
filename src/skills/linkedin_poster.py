"""LinkedIn Auto-Poster - Automatically posts business content to LinkedIn."""

import os
import json
import logging
from pathlib import Path
from datetime import datetime

import httpx

logger = logging.getLogger("LinkedInPoster")

LINKEDIN_API_BASE = "https://api.linkedin.com/v2"


class LinkedInPoster:
    """Posts business content to LinkedIn using LinkedIn API."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.access_token = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
        self.person_urn = os.getenv("LINKEDIN_PERSON_URN", "")  # urn:li:person:XXXXX
        self.org_urn = os.getenv("LINKEDIN_ORG_URN", "")  # urn:li:organization:XXXXX
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"
        self.posts_log = self.vault_path / "Logs" / "linkedin_posts.json"

    def create_post(self, text: str, visibility: str = "PUBLIC") -> dict:
        """Create a text post on LinkedIn."""
        if self.dry_run:
            logger.info(f"[DRY RUN] Would post to LinkedIn: {text[:80]}...")
            return self._log_post(text, "dry_run", "dry_run_id")

        if not self.access_token:
            logger.error("LinkedIn access token not configured")
            return {"error": "No access token"}

        author = self.org_urn or self.person_urn
        if not author:
            logger.error("No LinkedIn author URN configured")
            return {"error": "No author URN"}

        payload = {
            "author": author,
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {"text": text},
                    "shareMediaCategory": "NONE",
                }
            },
            "visibility": {
                "com.linkedin.ugc.MemberNetworkVisibility": visibility
            },
        }

        try:
            response = httpx.post(
                f"{LINKEDIN_API_BASE}/ugcPosts",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Content-Type": "application/json",
                    "X-Restli-Protocol-Version": "2.0.0",
                },
                timeout=30,
            )
            response.raise_for_status()
            post_id = response.headers.get("x-restli-id", "unknown")
            logger.info(f"LinkedIn post published: {post_id}")
            return self._log_post(text, "published", post_id)
        except httpx.HTTPStatusError as e:
            logger.error(f"LinkedIn API error: {e.response.status_code} - {e.response.text}")
            return {"error": str(e)}
        except Exception as e:
            logger.error(f"LinkedIn post failed: {e}")
            return {"error": str(e)}

    def create_article_post(self, text: str, article_url: str, title: str = "") -> dict:
        """Create a post with an article link."""
        if self.dry_run:
            logger.info(f"[DRY RUN] Would post article to LinkedIn: {title}")
            return self._log_post(text, "dry_run", "dry_run_id")

        if not self.access_token or not (self.org_urn or self.person_urn):
            return {"error": "LinkedIn not configured"}

        author = self.org_urn or self.person_urn
        payload = {
            "author": author,
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {"text": text},
                    "shareMediaCategory": "ARTICLE",
                    "media": [
                        {
                            "status": "READY",
                            "originalUrl": article_url,
                            "title": {"text": title or "Shared Article"},
                        }
                    ],
                }
            },
            "visibility": {
                "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
            },
        }

        try:
            response = httpx.post(
                f"{LINKEDIN_API_BASE}/ugcPosts",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Content-Type": "application/json",
                    "X-Restli-Protocol-Version": "2.0.0",
                },
                timeout=30,
            )
            response.raise_for_status()
            post_id = response.headers.get("x-restli-id", "unknown")
            return self._log_post(text, "published", post_id)
        except Exception as e:
            return {"error": str(e)}

    def generate_business_post(self, topic: str = "") -> str:
        """Generate a business post template from vault data."""
        goals_file = self.vault_path / "Business_Goals.md"
        goals_content = ""
        if goals_file.exists():
            goals_content = goals_file.read_text(encoding="utf-8")

        # Template-based post generation
        templates = [
            "Excited to share our progress on {topic}! Our team has been working hard to deliver exceptional results. #business #growth #innovation",
            "Key insight from this week: {topic}. Always learning, always growing. What are your thoughts? #leadership #learning",
            "We're thrilled to announce {topic}. This milestone represents our commitment to excellence. #milestone #success",
            "Reflecting on {topic} - every challenge is an opportunity in disguise. #entrepreneurship #mindset",
            "Our latest update on {topic}: Innovation drives progress. Stay tuned for more! #tech #innovation #update",
        ]

        import random
        template = random.choice(templates)
        post_text = template.format(topic=topic or "our latest developments")
        return post_text

    def schedule_post(self, text: str, scheduled_time: str = "") -> Path:
        """Schedule a post by creating a file in Pending_Approval."""
        timestamp = datetime.now()
        content = f"""---
type: social_post
platform: linkedin
scheduled: {scheduled_time or 'immediate'}
created: {timestamp.isoformat()}
status: pending_approval
---

## LinkedIn Post

{text}

## Post Details
- **Platform**: LinkedIn
- **Author**: {self.org_urn or self.person_urn or 'Not configured'}
- **Visibility**: PUBLIC
- **Scheduled**: {scheduled_time or 'Immediate (upon approval)'}

## To Approve
Move this file to /Approved folder.

## To Reject
Move this file to /Rejected folder.
"""
        filename = f"LINKEDIN_POST_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
        filepath = self.vault_path / "Pending_Approval" / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content, encoding="utf-8")
        logger.info(f"LinkedIn post scheduled for approval: {filename}")
        return filepath

    def get_post_analytics(self) -> dict:
        """Get summary of LinkedIn posting activity."""
        logs = self._read_posts_log()
        total = len(logs)
        published = len([l for l in logs if l.get("status") == "published"])
        dry_runs = len([l for l in logs if l.get("status") == "dry_run"])
        return {
            "total_posts": total,
            "published": published,
            "dry_runs": dry_runs,
            "last_post": logs[-1]["timestamp"] if logs else None,
        }

    def _log_post(self, text: str, status: str, post_id: str) -> dict:
        entry = {
            "timestamp": datetime.now().isoformat(),
            "text": text[:200],
            "status": status,
            "post_id": post_id,
            "platform": "linkedin",
        }
        logs = self._read_posts_log()
        logs.append(entry)
        self.posts_log.parent.mkdir(parents=True, exist_ok=True)
        self.posts_log.write_text(json.dumps(logs, indent=2), encoding="utf-8")
        return entry

    def _read_posts_log(self) -> list:
        if self.posts_log.exists():
            try:
                return json.loads(self.posts_log.read_text(encoding="utf-8"))
            except Exception:
                return []
        return []


def auto_post_business_update(vault_path: str, topic: str = "") -> dict:
    """Convenience function to auto-generate and schedule a LinkedIn post."""
    poster = LinkedInPoster(vault_path)
    text = poster.generate_business_post(topic)
    filepath = poster.schedule_post(text)
    return {"text": text, "approval_file": str(filepath), "status": "pending_approval"}


if __name__ == "__main__":
    import sys
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    result = auto_post_business_update(vault, "AI-powered automation")
    print(f"Post scheduled: {result}")
