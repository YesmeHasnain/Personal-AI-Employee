"""Audit Logger - Comprehensive logging for all AI Employee actions."""

import json
import logging
from pathlib import Path
from datetime import datetime


class AuditLogger:
    """Logs all AI Employee actions for review and compliance."""

    def __init__(self, vault_path: str):
        self.logs_path = Path(vault_path) / "Logs"
        self.logs_path.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger("AuditLogger")

    def log(
        self,
        action_type: str,
        actor: str = "ai_employee",
        target: str = "",
        parameters: dict = None,
        approval_status: str = "auto",
        approved_by: str = "system",
        result: str = "success",
        notes: str = "",
    ):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "action_type": action_type,
            "actor": actor,
            "target": target,
            "parameters": parameters or {},
            "approval_status": approval_status,
            "approved_by": approved_by,
            "result": result,
            "notes": notes,
        }

        log_file = self.logs_path / f"{datetime.now().strftime('%Y-%m-%d')}.json"
        logs = self._read_log_file(log_file)
        logs.append(entry)
        log_file.write_text(json.dumps(logs, indent=2, default=str), encoding="utf-8")
        self.logger.info(f"[AUDIT] {action_type} | {actor} -> {target} | {result}")
        return entry

    def get_today_logs(self) -> list:
        log_file = self.logs_path / f"{datetime.now().strftime('%Y-%m-%d')}.json"
        return self._read_log_file(log_file)

    def get_logs_for_date(self, date_str: str) -> list:
        log_file = self.logs_path / f"{date_str}.json"
        return self._read_log_file(log_file)

    def get_recent_logs(self, days: int = 7) -> list:
        from datetime import timedelta
        all_logs = []
        for i in range(days):
            date = datetime.now() - timedelta(days=i)
            date_str = date.strftime("%Y-%m-%d")
            all_logs.extend(self.get_logs_for_date(date_str))
        return sorted(all_logs, key=lambda x: x.get("timestamp", ""), reverse=True)

    def get_stats(self, days: int = 7) -> dict:
        logs = self.get_recent_logs(days)
        stats = {
            "total_actions": len(logs),
            "by_type": {},
            "by_result": {},
            "approvals_pending": 0,
            "errors": 0,
        }
        for log in logs:
            action = log.get("action_type", "unknown")
            result = log.get("result", "unknown")
            stats["by_type"][action] = stats["by_type"].get(action, 0) + 1
            stats["by_result"][result] = stats["by_result"].get(result, 0) + 1
            if log.get("approval_status") == "pending":
                stats["approvals_pending"] += 1
            if result == "error":
                stats["errors"] += 1
        return stats

    def _read_log_file(self, path: Path) -> list:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, Exception):
                return []
        return []
