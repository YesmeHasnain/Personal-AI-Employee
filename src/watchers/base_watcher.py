"""Base Watcher - Template for all AI Employee watchers."""

import time
import json
import logging
from pathlib import Path
from abc import ABC, abstractmethod
from datetime import datetime


class BaseWatcher(ABC):
    """Abstract base class for all watcher implementations."""

    def __init__(self, vault_path: str, check_interval: int = 60):
        self.vault_path = Path(vault_path)
        self.needs_action = self.vault_path / "Needs_Action"
        self.logs_path = self.vault_path / "Logs"
        self.check_interval = check_interval
        self.running = False
        self.stats = {"checked": 0, "items_found": 0, "errors": 0}

        self.logger = logging.getLogger(self.__class__.__name__)
        self._setup_logging()
        self._ensure_directories()

    def _setup_logging(self):
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)

    def _ensure_directories(self):
        self.needs_action.mkdir(parents=True, exist_ok=True)
        self.logs_path.mkdir(parents=True, exist_ok=True)

    def log_action(self, action_type: str, details: dict):
        log_file = self.logs_path / f"{datetime.now().strftime('%Y-%m-%d')}.json"
        entry = {
            "timestamp": datetime.now().isoformat(),
            "watcher": self.__class__.__name__,
            "action_type": action_type,
            "details": details,
        }

        logs = []
        if log_file.exists():
            try:
                logs = json.loads(log_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, Exception):
                logs = []

        logs.append(entry)
        log_file.write_text(json.dumps(logs, indent=2, default=str), encoding="utf-8")

    @abstractmethod
    def check_for_updates(self) -> list:
        """Return list of new items to process."""
        pass

    @abstractmethod
    def create_action_file(self, item) -> Path:
        """Create .md file in Needs_Action folder."""
        pass

    def get_status(self) -> dict:
        return {
            "name": self.__class__.__name__,
            "running": self.running,
            "check_interval": self.check_interval,
            "stats": self.stats,
            "last_check": datetime.now().isoformat(),
        }

    def run(self):
        self.running = True
        self.logger.info(f"Starting {self.__class__.__name__} (interval: {self.check_interval}s)")
        while self.running:
            try:
                self.stats["checked"] += 1
                items = self.check_for_updates()
                for item in items:
                    filepath = self.create_action_file(item)
                    self.stats["items_found"] += 1
                    self.log_action("item_detected", {
                        "file_created": str(filepath),
                        "item_summary": str(item)[:200],
                    })
                    self.logger.info(f"New item -> {filepath.name}")
            except KeyboardInterrupt:
                self.logger.info("Shutting down gracefully...")
                self.running = False
                break
            except Exception as e:
                self.stats["errors"] += 1
                self.logger.error(f"Error: {e}")
                self.log_action("error", {"error": str(e)})
            time.sleep(self.check_interval)

    def stop(self):
        self.running = False
        self.logger.info(f"Stopped {self.__class__.__name__}")
