"""File System Watcher - Monitors local drop folder for new files."""

import os
import shutil
import threading
from pathlib import Path
from datetime import datetime

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False

from .base_watcher import BaseWatcher


class DropFolderHandler(FileSystemEventHandler):
    """Handles new files dropped into the watch folder."""

    def __init__(self, watcher: "FileSystemWatcher"):
        self.watcher = watcher

    def on_created(self, event):
        if event.is_directory:
            return
        source = Path(event.src_path)
        if source.name.startswith("."):
            return
        self.watcher.process_file(source)


class FileSystemWatcher(BaseWatcher):
    """Watches a local folder for new file drops and creates action files."""

    def __init__(self, vault_path: str, watch_folder: str = None):
        super().__init__(vault_path, check_interval=5)
        self.watch_folder = Path(watch_folder or os.getenv("WATCH_FOLDER", str(Path(vault_path) / "Inbox")))
        self.watch_folder.mkdir(parents=True, exist_ok=True)
        self.observer = None
        self.processed_files: set = set()
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"

    def process_file(self, source: Path):
        if str(source) in self.processed_files:
            return
        self.processed_files.add(str(source))

        try:
            dest_name = f"FILE_{source.name}"
            dest = self.needs_action / "files" / dest_name
            dest.parent.mkdir(parents=True, exist_ok=True)

            shutil.copy2(source, dest)
            self.create_action_file({"source": source, "dest": dest})
            self.stats["items_found"] += 1
            self.logger.info(f"New file detected: {source.name}")
        except Exception as e:
            self.logger.error(f"Error processing file {source.name}: {e}")
            self.stats["errors"] += 1

    def check_for_updates(self) -> list:
        """Fallback polling check for files in watch folder."""
        new_files = []
        if self.watch_folder.exists():
            for f in self.watch_folder.iterdir():
                if f.is_file() and not f.name.startswith(".") and str(f) not in self.processed_files:
                    new_files.append({"source": f, "dest": None})
        return new_files

    def create_action_file(self, item) -> Path:
        source: Path = item["source"]
        timestamp = datetime.now()

        file_ext = source.suffix.lower()
        file_type = self._classify_file(file_ext)
        size = source.stat().st_size if source.exists() else 0
        size_str = self._format_size(size)

        content = f"""---
type: file_drop
source: filesystem
original_name: {source.name}
file_type: {file_type}
extension: {file_ext}
size: {size}
size_human: {size_str}
received: {timestamp.isoformat()}
priority: normal
status: pending
---

## File Details

- **Name:** {source.name}
- **Type:** {file_type}
- **Size:** {size_str}
- **Location:** {source.parent}
- **Detected:** {timestamp.strftime('%Y-%m-%d %H:%M:%S')}

## Suggested Actions
- [ ] Process file contents
- [ ] Categorize and archive
- [ ] Extract data if applicable
- [ ] Move to appropriate project folder
"""
        meta_path = self.needs_action / "files" / f"FILE_{source.stem}_{timestamp.strftime('%H%M%S')}.md"
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(content, encoding="utf-8")
        return meta_path

    def _classify_file(self, ext: str) -> str:
        categories = {
            "document": [".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt"],
            "spreadsheet": [".xls", ".xlsx", ".csv", ".ods"],
            "image": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp"],
            "archive": [".zip", ".tar", ".gz", ".rar", ".7z"],
            "code": [".py", ".js", ".ts", ".html", ".css", ".json", ".xml"],
            "data": [".json", ".xml", ".yaml", ".yml", ".toml"],
        }
        for category, extensions in categories.items():
            if ext in extensions:
                return category
        return "other"

    def _format_size(self, size: int) -> str:
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    def run(self):
        if WATCHDOG_AVAILABLE and not self.dry_run:
            handler = DropFolderHandler(self)
            self.observer = Observer()
            self.observer.schedule(handler, str(self.watch_folder), recursive=False)
            self.observer.start()
            self.logger.info(f"Watching folder: {self.watch_folder}")

            try:
                while self.running:
                    import time
                    time.sleep(1)
            except KeyboardInterrupt:
                self.observer.stop()
            self.observer.join()
        else:
            super().run()

    def stop(self):
        self.running = False
        if self.observer:
            self.observer.stop()


if __name__ == "__main__":
    import sys
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    watcher = FileSystemWatcher(vault)
    watcher.run()
