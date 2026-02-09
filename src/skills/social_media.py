"""Social Media Integration - Facebook, Instagram, and Twitter (X).

Uses:
- Meta Graph API for Facebook & Instagram
- Twitter API v2 for Twitter/X
All posts go through HITL approval in DRY_RUN mode.
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime

import httpx

logger = logging.getLogger("SocialMedia")


# ═══════════════════════════════════════════════
#  FACEBOOK / INSTAGRAM (Meta Graph API)
# ═══════════════════════════════════════════════

class FacebookPoster:
    """Post to Facebook Pages using Meta Graph API."""

    API_BASE = "https://graph.facebook.com/v19.0"

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.access_token = os.getenv("FACEBOOK_ACCESS_TOKEN", "")
        self.page_id = os.getenv("FACEBOOK_PAGE_ID", "")
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"

    def post_text(self, message: str) -> dict:
        if self.dry_run:
            logger.info(f"[DRY RUN] Facebook post: {message[:80]}...")
            return self._schedule_approval("facebook", message)

        if not self.access_token or not self.page_id:
            return {"error": "Facebook not configured (set FACEBOOK_ACCESS_TOKEN & FACEBOOK_PAGE_ID)"}

        try:
            response = httpx.post(
                f"{self.API_BASE}/{self.page_id}/feed",
                params={"access_token": self.access_token},
                data={"message": message},
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            self._log_post("facebook", message, data.get("id", ""))
            return {"status": "posted", "post_id": data.get("id")}
        except Exception as e:
            logger.error(f"Facebook post failed: {e}")
            return {"error": str(e)}

    def post_with_link(self, message: str, link: str) -> dict:
        if self.dry_run:
            return self._schedule_approval("facebook", f"{message}\n\nLink: {link}")

        if not self.access_token or not self.page_id:
            return {"error": "Facebook not configured"}

        try:
            response = httpx.post(
                f"{self.API_BASE}/{self.page_id}/feed",
                params={"access_token": self.access_token},
                data={"message": message, "link": link},
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            self._log_post("facebook", message, data.get("id", ""))
            return {"status": "posted", "post_id": data.get("id")}
        except Exception as e:
            return {"error": str(e)}

    def get_page_insights(self) -> dict:
        if not self.access_token or not self.page_id:
            return {"error": "Facebook not configured"}

        try:
            response = httpx.get(
                f"{self.API_BASE}/{self.page_id}/insights",
                params={
                    "access_token": self.access_token,
                    "metric": "page_impressions,page_engaged_users,page_post_engagements",
                    "period": "week",
                },
                timeout=30,
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"error": str(e)}

    def _schedule_approval(self, platform: str, content: str) -> dict:
        approval_dir = self.vault_path / "Pending_Approval"
        approval_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now()
        file_content = f"""---
type: social_post
platform: {platform}
created: {timestamp.isoformat()}
status: pending_approval
---

## {platform.title()} Post

{content}

## To Approve
Move this file to /Approved folder.

## To Reject
Move this file to /Rejected folder.
"""
        filename = f"{platform.upper()}_POST_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
        filepath = approval_dir / filename
        filepath.write_text(file_content, encoding="utf-8")
        return {"status": "pending_approval", "file": filename}

    def _log_post(self, platform: str, content: str, post_id: str):
        log_file = self.vault_path / "Logs" / "social_posts.json"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        logs = []
        if log_file.exists():
            try:
                logs = json.loads(log_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        logs.append({
            "timestamp": datetime.now().isoformat(),
            "platform": platform,
            "content": content[:200],
            "post_id": post_id,
        })
        log_file.write_text(json.dumps(logs, indent=2), encoding="utf-8")


class InstagramPoster:
    """Post to Instagram using Meta Graph API (Business/Creator accounts)."""

    API_BASE = "https://graph.facebook.com/v19.0"

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.access_token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
        self.ig_user_id = os.getenv("INSTAGRAM_USER_ID", "")
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"
        self.fb = FacebookPoster(vault_path)  # Reuse approval/logging

    def post_image(self, image_url: str, caption: str) -> dict:
        """Post an image to Instagram (requires publicly accessible image URL)."""
        if self.dry_run:
            logger.info(f"[DRY RUN] Instagram post: {caption[:80]}...")
            return self.fb._schedule_approval("instagram", f"Image: {image_url}\n\n{caption}")

        if not self.access_token or not self.ig_user_id:
            return {"error": "Instagram not configured (set INSTAGRAM_ACCESS_TOKEN & INSTAGRAM_USER_ID)"}

        try:
            # Step 1: Create media container
            container_resp = httpx.post(
                f"{self.API_BASE}/{self.ig_user_id}/media",
                params={"access_token": self.access_token},
                data={"image_url": image_url, "caption": caption},
                timeout=30,
            )
            container_resp.raise_for_status()
            container_id = container_resp.json().get("id")

            # Step 2: Publish the container
            publish_resp = httpx.post(
                f"{self.API_BASE}/{self.ig_user_id}/media_publish",
                params={"access_token": self.access_token},
                data={"creation_id": container_id},
                timeout=30,
            )
            publish_resp.raise_for_status()
            post_id = publish_resp.json().get("id")

            self.fb._log_post("instagram", caption, post_id)
            return {"status": "posted", "post_id": post_id}
        except Exception as e:
            logger.error(f"Instagram post failed: {e}")
            return {"error": str(e)}

    def post_carousel(self, items: list, caption: str) -> dict:
        """Post a carousel (multiple images) to Instagram."""
        if self.dry_run:
            return self.fb._schedule_approval("instagram", f"Carousel ({len(items)} images)\n\n{caption}")

        if not self.access_token or not self.ig_user_id:
            return {"error": "Instagram not configured"}

        try:
            # Create individual containers for each item
            children_ids = []
            for item in items:
                resp = httpx.post(
                    f"{self.API_BASE}/{self.ig_user_id}/media",
                    params={"access_token": self.access_token},
                    data={"image_url": item["url"], "is_carousel_item": True},
                    timeout=30,
                )
                resp.raise_for_status()
                children_ids.append(resp.json()["id"])

            # Create carousel container
            carousel_resp = httpx.post(
                f"{self.API_BASE}/{self.ig_user_id}/media",
                params={"access_token": self.access_token},
                data={
                    "media_type": "CAROUSEL",
                    "caption": caption,
                    "children": ",".join(children_ids),
                },
                timeout=30,
            )
            carousel_resp.raise_for_status()
            container_id = carousel_resp.json()["id"]

            # Publish
            pub_resp = httpx.post(
                f"{self.API_BASE}/{self.ig_user_id}/media_publish",
                params={"access_token": self.access_token},
                data={"creation_id": container_id},
                timeout=30,
            )
            pub_resp.raise_for_status()
            return {"status": "posted", "post_id": pub_resp.json().get("id")}
        except Exception as e:
            return {"error": str(e)}

    def get_insights(self) -> dict:
        if not self.access_token or not self.ig_user_id:
            return {"error": "Instagram not configured"}
        try:
            resp = httpx.get(
                f"{self.API_BASE}/{self.ig_user_id}/insights",
                params={
                    "access_token": self.access_token,
                    "metric": "impressions,reach,profile_views",
                    "period": "day",
                },
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            return {"error": str(e)}


# ═══════════════════════════════════════════════
#  TWITTER / X (API v2)
# ═══════════════════════════════════════════════

class TwitterPoster:
    """Post to Twitter/X using Twitter API v2 with OAuth 2.0."""

    API_BASE = "https://api.twitter.com/2"

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.bearer_token = os.getenv("TWITTER_BEARER_TOKEN", "")
        self.api_key = os.getenv("TWITTER_API_KEY", "")
        self.api_secret = os.getenv("TWITTER_API_SECRET", "")
        self.access_token = os.getenv("TWITTER_ACCESS_TOKEN", "")
        self.access_secret = os.getenv("TWITTER_ACCESS_SECRET", "")
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"
        self.fb = FacebookPoster(vault_path)  # Reuse approval/logging

    def post_tweet(self, text: str) -> dict:
        """Post a tweet."""
        if len(text) > 280:
            text = text[:277] + "..."

        if self.dry_run:
            logger.info(f"[DRY RUN] Tweet: {text[:80]}...")
            return self.fb._schedule_approval("twitter", text)

        if not self.access_token:
            return {"error": "Twitter not configured (set TWITTER_ACCESS_TOKEN)"}

        try:
            # Using OAuth 1.0a for posting
            from requests_oauthlib import OAuth1Session
            oauth = OAuth1Session(
                self.api_key,
                client_secret=self.api_secret,
                resource_owner_key=self.access_token,
                resource_owner_secret=self.access_secret,
            )
            response = oauth.post(
                f"{self.API_BASE}/tweets",
                json={"text": text},
            )
            response.raise_for_status()
            data = response.json()
            tweet_id = data.get("data", {}).get("id", "")
            self.fb._log_post("twitter", text, tweet_id)
            return {"status": "posted", "tweet_id": tweet_id}
        except ImportError:
            # Fallback: use httpx with Bearer token
            try:
                response = httpx.post(
                    f"{self.API_BASE}/tweets",
                    json={"text": text},
                    headers={"Authorization": f"Bearer {self.bearer_token}"},
                    timeout=30,
                )
                response.raise_for_status()
                data = response.json()
                tweet_id = data.get("data", {}).get("id", "")
                self.fb._log_post("twitter", text, tweet_id)
                return {"status": "posted", "tweet_id": tweet_id}
            except Exception as e:
                return {"error": str(e)}
        except Exception as e:
            logger.error(f"Tweet failed: {e}")
            return {"error": str(e)}

    def post_thread(self, tweets: list) -> dict:
        """Post a thread of tweets."""
        if self.dry_run:
            thread_text = "\n---\n".join(tweets)
            return self.fb._schedule_approval("twitter", f"Thread ({len(tweets)} tweets):\n{thread_text}")

        results = []
        reply_to_id = None
        for tweet_text in tweets:
            payload = {"text": tweet_text}
            if reply_to_id:
                payload["reply"] = {"in_reply_to_tweet_id": reply_to_id}

            result = self.post_tweet(tweet_text)
            if "tweet_id" in result:
                reply_to_id = result["tweet_id"]
            results.append(result)

        return {"status": "thread_posted", "tweets": results}

    def search_mentions(self, max_results: int = 10) -> dict:
        """Search for recent mentions."""
        if not self.bearer_token:
            return {"error": "Twitter bearer token not configured"}

        try:
            resp = httpx.get(
                f"{self.API_BASE}/users/me/mentions",
                headers={"Authorization": f"Bearer {self.bearer_token}"},
                params={"max_results": max_results},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            return {"error": str(e)}


# ═══════════════════════════════════════════════
#  UNIFIED SOCIAL MEDIA MANAGER
# ═══════════════════════════════════════════════

class SocialMediaManager:
    """Unified manager for all social media platforms."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.facebook = FacebookPoster(vault_path)
        self.instagram = InstagramPoster(vault_path)
        self.twitter = TwitterPoster(vault_path)

    def post_everywhere(self, message: str, platforms: list = None) -> dict:
        """Post the same message to multiple platforms."""
        if platforms is None:
            platforms = ["facebook", "twitter", "linkedin"]

        results = {}
        for platform in platforms:
            if platform == "facebook":
                results["facebook"] = self.facebook.post_text(message)
            elif platform == "instagram":
                results["instagram"] = {"note": "Instagram requires an image URL"}
            elif platform == "twitter":
                results["twitter"] = self.twitter.post_tweet(message[:280])
            elif platform == "linkedin":
                from .linkedin_poster import LinkedInPoster
                poster = LinkedInPoster(str(self.vault_path))
                results["linkedin"] = poster.create_post(message)

        return results

    def generate_weekly_summary(self) -> str:
        """Generate a summary of all social media activity."""
        log_file = self.vault_path / "Logs" / "social_posts.json"
        if not log_file.exists():
            return "No social media activity to report."

        try:
            logs = json.loads(log_file.read_text(encoding="utf-8"))
        except Exception:
            return "Error reading social media logs."

        # Count by platform
        counts = {}
        for log in logs:
            platform = log.get("platform", "unknown")
            counts[platform] = counts.get(platform, 0) + 1

        summary = f"""---
generated: {datetime.now().isoformat()}
type: social_media_summary
---

# Social Media Weekly Summary

## Post Counts
| Platform | Posts |
|----------|-------|
"""
        for platform, count in counts.items():
            summary += f"| {platform.title()} | {count} |\n"

        summary += f"""
## Total Posts: {len(logs)}
## Last Post: {logs[-1]['timestamp'] if logs else 'N/A'}

---
*Generated by AI Employee Social Media Manager*
"""
        # Save summary
        summary_path = self.vault_path / "Briefings" / f"social_summary_{datetime.now().strftime('%Y-%m-%d')}.md"
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(summary, encoding="utf-8")
        return summary


if __name__ == "__main__":
    import sys
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    manager = SocialMediaManager(vault)
    result = manager.post_everywhere("Testing AI Employee social media integration! #AI #automation")
    print(json.dumps(result, indent=2, default=str))
