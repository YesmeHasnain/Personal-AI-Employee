"""Security utilities for the AI Employee."""

import os
import hashlib
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class SecurityManager:
    """Manages security policies and rate limiting."""

    def __init__(self):
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"
        self.dev_mode = os.getenv("DEV_MODE", "true").lower() == "true"
        self.action_counts: dict = {}
        self.rate_limits = {
            "email_send": int(os.getenv("RATE_LIMIT_EMAIL", "10")),
            "payment": int(os.getenv("RATE_LIMIT_PAYMENT", "3")),
            "social_post": int(os.getenv("RATE_LIMIT_SOCIAL", "5")),
            "api_call": int(os.getenv("RATE_LIMIT_API", "100")),
        }

    def check_rate_limit(self, action_type: str) -> bool:
        current_hour = datetime.now().strftime("%Y-%m-%d-%H")
        key = f"{action_type}_{current_hour}"

        count = self.action_counts.get(key, 0)
        limit = self.rate_limits.get(action_type, 50)

        if count >= limit:
            logger.warning(f"Rate limit exceeded for {action_type}: {count}/{limit}")
            return False

        self.action_counts[key] = count + 1
        return True

    def requires_approval(self, action_type: str, amount: float = 0, is_new_contact: bool = False) -> bool:
        if action_type == "payment":
            if amount > 100 or is_new_contact:
                return True
            return amount > 50

        if action_type == "email_send":
            return is_new_contact

        if action_type == "social_reply":
            return True

        if action_type == "file_delete":
            return True

        return False

    def validate_action(self, action_type: str, **kwargs) -> dict:
        result = {"allowed": True, "reason": "", "requires_approval": False}

        if self.dev_mode and action_type in ("payment", "email_send", "social_post"):
            result["allowed"] = False
            result["reason"] = "DEV_MODE is enabled - external actions blocked"
            return result

        if not self.check_rate_limit(action_type):
            result["allowed"] = False
            result["reason"] = f"Rate limit exceeded for {action_type}"
            return result

        if self.requires_approval(action_type, **kwargs):
            result["requires_approval"] = True
            result["reason"] = f"{action_type} requires human approval"

        return result

    @staticmethod
    def hash_sensitive_data(data: str) -> str:
        return hashlib.sha256(data.encode()).hexdigest()[:12]

    @staticmethod
    def check_env_security():
        issues = []
        env_file = Path(".env")
        gitignore = Path(".gitignore")

        if env_file.exists():
            if gitignore.exists():
                content = gitignore.read_text()
                if ".env" not in content:
                    issues.append(".env file exists but is not in .gitignore")
            else:
                issues.append(".env file exists but no .gitignore found")

        sensitive_vars = ["GMAIL_CLIENT_SECRET", "BANK_API_TOKEN", "WHATSAPP_SESSION_PATH"]
        for var in sensitive_vars:
            val = os.getenv(var, "")
            if val and len(val) < 10:
                issues.append(f"{var} seems too short - verify it's correct")

        return issues
