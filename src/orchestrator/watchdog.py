"""Watchdog - Monitor and restart critical processes."""

import os
import signal
import subprocess
import time
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger("Watchdog")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


PROCESSES = {
    "orchestrator": {"cmd": "python -m src.orchestrator.orchestrator", "critical": True},
    "web_dashboard": {"cmd": "python -m web_dashboard.app", "critical": False},
}

PID_DIR = Path(os.getenv("PID_DIR", "./pids"))
PID_DIR.mkdir(parents=True, exist_ok=True)


def is_process_running(pid_file: Path) -> bool:
    if not pid_file.exists():
        return False
    try:
        pid = int(pid_file.read_text().strip())
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, ValueError, PermissionError):
        pid_file.unlink(missing_ok=True)
        return False


def start_process(name: str, cmd: str) -> int:
    try:
        proc = subprocess.Popen(
            cmd.split(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        pid_file = PID_DIR / f"{name}.pid"
        pid_file.write_text(str(proc.pid))
        logger.info(f"Started {name} (PID: {proc.pid})")
        return proc.pid
    except Exception as e:
        logger.error(f"Failed to start {name}: {e}")
        return -1


def check_and_restart():
    for name, config in PROCESSES.items():
        pid_file = PID_DIR / f"{name}.pid"
        if not is_process_running(pid_file):
            logger.warning(f"{name} is not running, restarting...")
            start_process(name, config["cmd"])


def run_watchdog(interval: int = 60):
    logger.info("Watchdog started - monitoring processes...")
    try:
        while True:
            check_and_restart()
            time.sleep(interval)
    except KeyboardInterrupt:
        logger.info("Watchdog stopped.")


if __name__ == "__main__":
    run_watchdog()
