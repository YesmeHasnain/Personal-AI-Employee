"""Scheduler - Manages scheduled and continuous operations.

Supports:
- Scheduled: Daily briefings, weekly audits (via Windows Task Scheduler or internal)
- Continuous: Watcher loops
- Project-Based: Manual triggers via file drops

Also provides scripts to register Windows Task Scheduler tasks.
"""

import os
import json
import subprocess
import logging
from pathlib import Path
from datetime import datetime, timedelta

logger = logging.getLogger("Scheduler")

PROJECT_ROOT = Path(__file__).parent.parent.parent
PYTHON_EXE = os.getenv(
    "PYTHON_EXE",
    r"C:\Users\1\AppData\Local\Programs\Python\Python313\python.exe"
)


# ── Scheduled task definitions ──────────────────────────────────
SCHEDULED_TASKS = {
    "daily_briefing": {
        "description": "Generate daily CEO briefing at 8:00 AM",
        "script": str(PROJECT_ROOT / "src" / "skills" / "ceo_briefing.py"),
        "args": [str(PROJECT_ROOT / "AI_Employee_Vault")],
        "schedule": "DAILY",
        "time": "08:00",
    },
    "weekly_audit": {
        "description": "Run weekly business audit on Sunday at 9:00 PM",
        "script": str(PROJECT_ROOT / "src" / "skills" / "audit_logic.py"),
        "args": [str(PROJECT_ROOT / "AI_Employee_Vault")],
        "schedule": "WEEKLY",
        "day": "SUN",
        "time": "21:00",
    },
    "reasoning_loop": {
        "description": "Process Needs_Action items every 15 minutes",
        "script": str(PROJECT_ROOT / "src" / "skills" / "reasoning_loop.py"),
        "args": [str(PROJECT_ROOT / "AI_Employee_Vault")],
        "schedule": "MINUTE",
        "interval": 15,
    },
    "linkedin_post": {
        "description": "Schedule LinkedIn business post daily at 10:00 AM",
        "script": str(PROJECT_ROOT / "src" / "skills" / "linkedin_poster.py"),
        "args": [str(PROJECT_ROOT / "AI_Employee_Vault")],
        "schedule": "DAILY",
        "time": "10:00",
    },
}


def register_windows_task(task_name: str, task_config: dict) -> bool:
    """Register a task in Windows Task Scheduler using schtasks."""
    script = task_config["script"]
    args = " ".join(task_config.get("args", []))
    schedule = task_config["schedule"]

    cmd_base = f'schtasks /Create /TN "AIEmployee\\{task_name}" /F'
    cmd_base += f' /TR "\\"{PYTHON_EXE}\\" \\"{script}\\" {args}"'

    if schedule == "DAILY":
        cmd_base += f" /SC DAILY /ST {task_config['time']}"
    elif schedule == "WEEKLY":
        cmd_base += f" /SC WEEKLY /D {task_config['day']} /ST {task_config['time']}"
    elif schedule == "MINUTE":
        cmd_base += f" /SC MINUTE /MO {task_config['interval']}"
    else:
        logger.error(f"Unknown schedule type: {schedule}")
        return False

    try:
        result = subprocess.run(cmd_base, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            logger.info(f"Registered task: {task_name}")
            return True
        else:
            logger.error(f"Failed to register {task_name}: {result.stderr}")
            return False
    except Exception as e:
        logger.error(f"Error registering task: {e}")
        return False


def unregister_windows_task(task_name: str) -> bool:
    """Remove a task from Windows Task Scheduler."""
    try:
        result = subprocess.run(
            f'schtasks /Delete /TN "AIEmployee\\{task_name}" /F',
            shell=True, capture_output=True, text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def register_all_tasks() -> dict:
    """Register all scheduled tasks in Windows Task Scheduler."""
    results = {}
    for name, config in SCHEDULED_TASKS.items():
        success = register_windows_task(name, config)
        results[name] = "registered" if success else "failed"
        logger.info(f"  {name}: {'OK' if success else 'FAILED'}")
    return results


def unregister_all_tasks() -> dict:
    """Remove all AI Employee tasks from Windows Task Scheduler."""
    results = {}
    for name in SCHEDULED_TASKS:
        success = unregister_windows_task(name)
        results[name] = "removed" if success else "failed"
    return results


def list_registered_tasks() -> list:
    """List all registered AIEmployee tasks."""
    try:
        result = subprocess.run(
            'schtasks /Query /FO JSON /TN "AIEmployee"',
            shell=True, capture_output=True, text=True,
        )
        if result.returncode == 0:
            return json.loads(result.stdout)
        return []
    except Exception:
        return []


def generate_setup_script() -> str:
    """Generate a .bat file to register all scheduled tasks."""
    lines = ["@echo off", "echo Setting up AI Employee scheduled tasks...", ""]

    for name, config in SCHEDULED_TASKS.items():
        script = config["script"]
        args = " ".join(config.get("args", []))
        schedule = config["schedule"]

        cmd = f'schtasks /Create /TN "AIEmployee\\{name}" /F'
        cmd += f' /TR "\\"{PYTHON_EXE}\\" \\"{script}\\" {args}"'

        if schedule == "DAILY":
            cmd += f" /SC DAILY /ST {config['time']}"
        elif schedule == "WEEKLY":
            cmd += f" /SC WEEKLY /D {config['day']} /ST {config['time']}"
        elif schedule == "MINUTE":
            cmd += f" /SC MINUTE /MO {config['interval']}"

        lines.append(f"echo Registering: {name} - {config['description']}")
        lines.append(cmd)
        lines.append(f'if %errorlevel% neq 0 echo FAILED: {name}')
        lines.append("")

    lines.append("echo.")
    lines.append("echo All tasks registered!")
    lines.append("pause")

    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        action = sys.argv[1]
        if action == "register":
            print("Registering all scheduled tasks...")
            results = register_all_tasks()
            print(json.dumps(results, indent=2))
        elif action == "unregister":
            print("Removing all scheduled tasks...")
            results = unregister_all_tasks()
            print(json.dumps(results, indent=2))
        elif action == "generate-bat":
            bat = generate_setup_script()
            bat_path = PROJECT_ROOT / "setup_scheduler.bat"
            bat_path.write_text(bat, encoding="utf-8")
            print(f"Setup script saved to: {bat_path}")
        elif action == "list":
            tasks = list_registered_tasks()
            print(json.dumps(tasks, indent=2))
    else:
        print("Usage: scheduler.py [register|unregister|generate-bat|list]")
