"""Master Orchestrator - The glue that ties all AI Employee components together."""

import os
import json
import shutil
import threading
import time
import logging
from pathlib import Path
from datetime import datetime

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.watchers import GmailWatcher, WhatsAppWatcher, FileSystemWatcher
from src.utils import AuditLogger, SecurityManager, ErrorRecoveryManager
from src.skills.reasoning_loop import process_needs_action
from src.orchestrator.ralph_wiggum import RalphWiggumLoop


class Orchestrator:
    """Master orchestrator that coordinates watchers, reasoning, and actions."""

    def __init__(self, vault_path: str = None):
        self.vault_path = Path(vault_path or os.getenv("VAULT_PATH", "./AI_Employee_Vault"))
        self.vault_path.mkdir(parents=True, exist_ok=True)

        self.logger = logging.getLogger("Orchestrator")
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )

        self.audit = AuditLogger(str(self.vault_path))
        self.security = SecurityManager()
        self.error_recovery = ErrorRecoveryManager(str(self.vault_path))
        self.ralph_loop = RalphWiggumLoop(str(self.vault_path))

        self.watchers = {}
        self.watcher_threads = {}
        self.running = False
        self.check_interval = int(os.getenv("ORCHESTRATOR_INTERVAL", "10"))

        self._folders = {
            "inbox": self.vault_path / "Inbox",
            "needs_action": self.vault_path / "Needs_Action",
            "plans": self.vault_path / "Plans",
            "pending_approval": self.vault_path / "Pending_Approval",
            "approved": self.vault_path / "Approved",
            "rejected": self.vault_path / "Rejected",
            "done": self.vault_path / "Done",
            "in_progress": self.vault_path / "In_Progress",
            "logs": self.vault_path / "Logs",
            "briefings": self.vault_path / "Briefings",
        }
        for folder in self._folders.values():
            folder.mkdir(parents=True, exist_ok=True)

    def init_watchers(self):
        vault = str(self.vault_path)
        self.watchers["gmail"] = GmailWatcher(vault)
        self.watchers["whatsapp"] = WhatsAppWatcher(vault)
        self.watchers["filesystem"] = FileSystemWatcher(vault)
        self.logger.info(f"Initialized {len(self.watchers)} watchers")

    def start_watchers(self):
        for name, watcher in self.watchers.items():
            thread = threading.Thread(target=watcher.run, name=f"watcher-{name}", daemon=True)
            thread.start()
            self.watcher_threads[name] = thread
            self.logger.info(f"Started watcher: {name}")

    def check_needs_action(self) -> list:
        items = []
        needs_action = self._folders["needs_action"]
        for subfolder in needs_action.iterdir():
            if subfolder.is_dir():
                for f in subfolder.glob("*.md"):
                    items.append(f)
            elif subfolder.suffix == ".md":
                items.append(subfolder)
        return items

    def check_approved(self) -> list:
        items = []
        approved = self._folders["approved"]
        for f in approved.glob("*.md"):
            items.append(f)
        return items

    def process_approved_actions(self):
        approved_items = self.check_approved()
        for item in approved_items:
            try:
                content = item.read_text(encoding="utf-8")
                self.logger.info(f"Executing approved action: {item.name}")
                self.audit.log(
                    action_type="execute_approved",
                    target=item.name,
                    approval_status="approved",
                    approved_by="human",
                )
                dest = self._folders["done"] / item.name
                shutil.move(str(item), str(dest))
                self.logger.info(f"Completed: {item.name} -> Done/")
            except Exception as e:
                self.logger.error(f"Error processing approved action {item.name}: {e}")

    def update_dashboard(self):
        needs_action = len(self.check_needs_action())
        pending_approval = len(list(self._folders["pending_approval"].glob("*.md")))
        done_today = len([
            f for f in self._folders["done"].glob("*.md")
            if datetime.fromtimestamp(f.stat().st_mtime).date() == datetime.now().date()
        ])
        in_progress = len(list(self._folders["in_progress"].glob("*.md")))

        watcher_status = {}
        for name, watcher in self.watchers.items():
            watcher_status[name] = "Running" if watcher.running else "Stopped"

        recent_logs = self.audit.get_today_logs()[-5:]
        activity_lines = []
        for log in recent_logs:
            ts = log.get("timestamp", "")[:19]
            action = log.get("action_type", "unknown")
            target = log.get("target", "")
            activity_lines.append(f"- [{ts}] {action}: {target}")

        dashboard = f"""---
last_updated: {datetime.now().isoformat()}
auto_refresh: true
owner: local_agent
---

# AI Employee Dashboard

## System Status
| Component | Status | Last Check |
|-----------|--------|------------|
| Gmail Watcher | {watcher_status.get('gmail', 'N/A')} | {datetime.now().strftime('%H:%M:%S')} |
| WhatsApp Watcher | {watcher_status.get('whatsapp', 'N/A')} | {datetime.now().strftime('%H:%M:%S')} |
| File Watcher | {watcher_status.get('filesystem', 'N/A')} | {datetime.now().strftime('%H:%M:%S')} |
| Orchestrator | Running | {datetime.now().strftime('%H:%M:%S')} |

## Quick Stats
- **Pending Tasks**: {needs_action}
- **In Progress**: {in_progress}
- **Completed Today**: {done_today}
- **Approvals Waiting**: {pending_approval}

## Recent Activity
{chr(10).join(activity_lines) if activity_lines else '_No recent activity_'}

---
*Dashboard auto-updated by AI Employee at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
        dashboard_file = self.vault_path / "Dashboard.md"
        dashboard_file.write_text(dashboard, encoding="utf-8")

    def get_system_status(self) -> dict:
        return {
            "running": self.running,
            "vault_path": str(self.vault_path),
            "watchers": {
                name: {
                    "running": w.running,
                    "stats": w.stats,
                    "thread_alive": self.watcher_threads.get(name, threading.Thread()).is_alive(),
                }
                for name, w in self.watchers.items()
            },
            "folders": {
                name: len(list(path.glob("*.md"))) if path.exists() else 0
                for name, path in self._folders.items()
            },
            "audit_stats": self.audit.get_stats(days=1),
            "error_recovery": self.error_recovery.get_status(),
            "ralph_wiggum": self.ralph_loop.stats,
            "timestamp": datetime.now().isoformat(),
        }

    def run_reasoning_loop(self):
        """Process Needs_Action items through the reasoning loop."""
        try:
            results = process_needs_action(str(self.vault_path))
            if results:
                self.logger.info(f"Reasoning loop processed {len(results)} items")
                for r in results:
                    self.audit.log(
                        action_type="reasoning_loop",
                        target=r.get("item", ""),
                        notes=f"Plan: {r.get('plan', 'N/A')}",
                    )
        except Exception as e:
            self.logger.error(f"Reasoning loop error: {e}")

    def run_ralph_wiggum_cycle(self):
        """Run one cycle of the Ralph Wiggum task loop."""
        try:
            task = self.ralph_loop.pick_next_task()
            if task:
                success = self.ralph_loop.process_task(task)
                status = "completed" if success else "needs_attention"
                self.audit.log(
                    action_type="ralph_wiggum",
                    target=task.name,
                    result=status,
                )
        except Exception as e:
            self.logger.error(f"Ralph Wiggum error: {e}")

    def run_recovery_cycle(self):
        """Run error recovery health checks."""
        try:
            self.error_recovery.run_recovery_cycle()
        except Exception as e:
            self.logger.error(f"Recovery cycle error: {e}")

    def run(self):
        self.running = True
        self.logger.info("=" * 60)
        self.logger.info("  AI Employee Orchestrator Starting...")
        self.logger.info(f"  Vault: {self.vault_path}")
        self.logger.info("=" * 60)

        self.init_watchers()
        self.start_watchers()

        self.audit.log(action_type="system_start", actor="orchestrator", notes="AI Employee started")

        cycle_count = 0
        try:
            while self.running:
                cycle_count += 1

                # Every cycle: process approved actions & update dashboard
                self.process_approved_actions()
                self.update_dashboard()

                # Every 3rd cycle: run reasoning loop
                if cycle_count % 3 == 0:
                    self.run_reasoning_loop()

                # Every 5th cycle: run Ralph Wiggum task processing
                if cycle_count % 5 == 0:
                    self.run_ralph_wiggum_cycle()

                # Every 30th cycle: run error recovery
                if cycle_count % 30 == 0:
                    self.run_recovery_cycle()

                time.sleep(self.check_interval)
        except KeyboardInterrupt:
            self.logger.info("Shutting down AI Employee...")
        finally:
            self.stop()

    def stop(self):
        self.running = False
        for name, watcher in self.watchers.items():
            watcher.stop()
            self.logger.info(f"Stopped watcher: {name}")
        self.audit.log(action_type="system_stop", actor="orchestrator", notes="AI Employee stopped")
        self.logger.info("AI Employee stopped.")


if __name__ == "__main__":
    orchestrator = Orchestrator()
    orchestrator.run()
