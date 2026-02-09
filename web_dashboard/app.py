"""AI Employee Web Dashboard - Beautiful animated real-time dashboard."""

import os
import json
import shutil
from pathlib import Path
from datetime import datetime, timedelta

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
import asyncio
import uvicorn

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.orchestrator.orchestrator import Orchestrator
from src.utils.audit_logger import AuditLogger

app = FastAPI(title="AI Employee Dashboard", version="1.0.0")

BASE_DIR = Path(__file__).parent
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

VAULT_PATH = Path(os.getenv("VAULT_PATH", str(Path(__file__).parent.parent / "AI_Employee_Vault")))
audit_logger = AuditLogger(str(VAULT_PATH))
orchestrator = None

connected_clients: list[WebSocket] = []


@app.on_event("startup")
async def startup():
    global orchestrator
    orchestrator = Orchestrator(str(VAULT_PATH))
    orchestrator.init_watchers()


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/status")
async def get_status():
    if orchestrator:
        return JSONResponse(orchestrator.get_system_status())
    return JSONResponse({"error": "Orchestrator not initialized"})


@app.get("/api/stats")
async def get_stats():
    needs_action = _count_files(VAULT_PATH / "Needs_Action")
    pending = _count_files(VAULT_PATH / "Pending_Approval")
    done_today = _count_today_files(VAULT_PATH / "Done")
    in_progress = _count_files(VAULT_PATH / "In_Progress")
    total_done = _count_files(VAULT_PATH / "Done")

    return JSONResponse({
        "needs_action": needs_action,
        "pending_approval": pending,
        "done_today": done_today,
        "in_progress": in_progress,
        "total_done": total_done,
        "watchers": {
            name: {"running": w.running, "stats": w.stats}
            for name, w in (orchestrator.watchers.items() if orchestrator else {}.items())
        },
    })


@app.get("/api/activity")
async def get_activity():
    logs = audit_logger.get_recent_logs(days=7)[:50]
    return JSONResponse(logs)


@app.get("/api/files/{folder}")
async def get_folder_files(folder: str):
    folder_path = VAULT_PATH / folder.replace("-", "_").title().replace(" ", "_")
    if not folder_path.exists():
        folder_path = VAULT_PATH / folder
    if not folder_path.exists():
        return JSONResponse([])

    files = []
    for f in sorted(folder_path.rglob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            content = f.read_text(encoding="utf-8")
            files.append({
                "name": f.name,
                "path": str(f.relative_to(VAULT_PATH)),
                "size": f.stat().st_size,
                "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
                "preview": content[:300],
            })
        except Exception:
            pass
    return JSONResponse(files[:20])


@app.post("/api/approve/{filename}")
async def approve_file(filename: str):
    source = VAULT_PATH / "Pending_Approval" / filename
    if source.exists():
        dest = VAULT_PATH / "Approved" / filename
        shutil.move(str(source), str(dest))
        audit_logger.log("approval", target=filename, approval_status="approved", approved_by="human")
        return JSONResponse({"status": "approved", "file": filename})
    return JSONResponse({"error": "File not found"}, status_code=404)


@app.post("/api/reject/{filename}")
async def reject_file(filename: str):
    source = VAULT_PATH / "Pending_Approval" / filename
    if source.exists():
        dest = VAULT_PATH / "Rejected" / filename
        shutil.move(str(source), str(dest))
        audit_logger.log("rejection", target=filename, approval_status="rejected", approved_by="human")
        return JSONResponse({"status": "rejected", "file": filename})
    return JSONResponse({"error": "File not found"}, status_code=404)


@app.get("/api/briefings")
async def get_briefings():
    briefings_path = VAULT_PATH / "Briefings"
    files = []
    if briefings_path.exists():
        for f in sorted(briefings_path.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
            content = f.read_text(encoding="utf-8")
            files.append({"name": f.name, "content": content, "date": f.stem[:10]})
    return JSONResponse(files[:10])


@app.get("/api/error-recovery")
async def get_error_recovery():
    if orchestrator:
        return JSONResponse(orchestrator.error_recovery.get_status())
    return JSONResponse({"error": "Not initialized"})


@app.get("/api/ralph-wiggum")
async def get_ralph_status():
    if orchestrator:
        return JSONResponse(orchestrator.ralph_loop.stats)
    return JSONResponse({"error": "Not initialized"})


@app.get("/api/dead-letter-queue")
async def get_dlq():
    if orchestrator:
        items = orchestrator.error_recovery.dlq.list_items()
        return JSONResponse(items)
    return JSONResponse([])


@app.post("/api/dlq/retry/{filename}")
async def retry_dlq_item(filename: str):
    if orchestrator:
        success = orchestrator.error_recovery.dlq.retry_item(filename, str(VAULT_PATH))
        if success:
            return JSONResponse({"status": "retrying", "file": filename})
        return JSONResponse({"error": "Failed to retry"}, status_code=400)
    return JSONResponse({"error": "Not initialized"}, status_code=500)


@app.get("/api/circuits")
async def get_circuits():
    if orchestrator:
        return JSONResponse({
            k: v.to_dict() for k, v in orchestrator.error_recovery.circuits.items()
        })
    return JSONResponse({})


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.append(websocket)
    try:
        while True:
            stats = {
                "needs_action": _count_files(VAULT_PATH / "Needs_Action"),
                "pending_approval": _count_files(VAULT_PATH / "Pending_Approval"),
                "done_today": _count_today_files(VAULT_PATH / "Done"),
                "in_progress": _count_files(VAULT_PATH / "In_Progress"),
                "total_done": _count_files(VAULT_PATH / "Done"),
                "dlq_count": len(orchestrator.error_recovery.dlq.list_items()) if orchestrator else 0,
                "ralph_tasks": orchestrator.ralph_loop.stats.get("tasks_completed", 0) if orchestrator else 0,
                "timestamp": datetime.now().isoformat(),
            }
            await websocket.send_json(stats)
            await asyncio.sleep(3)
    except WebSocketDisconnect:
        connected_clients.remove(websocket)


def _count_files(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    for f in path.rglob("*.md"):
        count += 1
    return count


def _count_today_files(path: Path) -> int:
    if not path.exists():
        return 0
    today = datetime.now().date()
    count = 0
    for f in path.rglob("*.md"):
        if datetime.fromtimestamp(f.stat().st_mtime).date() == today:
            count += 1
    return count


if __name__ == "__main__":
    uvicorn.run("web_dashboard.app:app", host="0.0.0.0", port=8000, reload=True)
