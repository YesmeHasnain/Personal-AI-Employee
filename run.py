"""
AI Employee - Main Entry Point
Starts the orchestrator and web dashboard.
"""

import os
import sys
import threading
import logging
from pathlib import Path

# Load environment
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.orchestrator.orchestrator import Orchestrator
from src.skills.ceo_briefing import save_briefing


def start_dashboard():
    """Start the web dashboard in a separate thread."""
    try:
        import uvicorn
        uvicorn.run(
            "web_dashboard.app:app",
            host=os.getenv("DASHBOARD_HOST", "0.0.0.0"),
            port=int(os.getenv("DASHBOARD_PORT", "8000")),
            log_level="info",
        )
    except ImportError:
        print("[!] FastAPI/Uvicorn not installed. Run: pip install fastapi uvicorn[standard]")
    except Exception as e:
        print(f"[!] Dashboard error: {e}")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    logger = logging.getLogger("AI_Employee")

    vault_path = os.getenv("VAULT_PATH", "./AI_Employee_Vault")

    mode = "DRY RUN" if os.getenv("DRY_RUN", "true") == "true" else "LIVE"
    print("")
    print("  ======================================================")
    print("  |                                                    |")
    print("  |        PERSONAL AI EMPLOYEE  v1.0                  |")
    print("  |        Your Digital FTE - Always On                |")
    print("  |                                                    |")
    print(f"  |   Dashboard: http://localhost:8888                  |")
    print(f"  |   Mode: {mode:<42}|")
    print("  |                                                    |")
    print("  ======================================================")

    # Generate initial briefing
    try:
        briefing_path = save_briefing(vault_path)
        logger.info(f"Initial briefing generated: {briefing_path}")
    except Exception as e:
        logger.warning(f"Could not generate briefing: {e}")

    # Start web dashboard in background
    dashboard_thread = threading.Thread(target=start_dashboard, daemon=True)
    dashboard_thread.start()
    logger.info("Web dashboard starting on http://localhost:8888")

    # Start orchestrator (blocking)
    orchestrator = Orchestrator(vault_path)
    try:
        orchestrator.run()
    except KeyboardInterrupt:
        logger.info("Shutting down AI Employee...")
        orchestrator.stop()


if __name__ == "__main__":
    main()
