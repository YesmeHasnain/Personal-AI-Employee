# Personal AI Employee - Project Instructions

## Overview
This is a Personal AI Employee system that autonomously manages personal and business affairs using Claude Code as the reasoning engine and Obsidian as the management dashboard.

## Architecture
- **Brain**: Claude Code (reasoning engine)
- **Memory/GUI**: Obsidian vault at `./AI_Employee_Vault/`
- **Senses**: Python watcher scripts in `./src/watchers/`
- **Hands**: MCP servers for external actions
- **Dashboard**: FastAPI web app at `./web_dashboard/`
- **Self-Healing**: Error recovery with circuit breakers + DLQ
- **Task Loop**: Ralph Wiggum stop-hook pattern for thorough completion

## Key Folders
- `/Needs_Action/` - New items to process
- `/Plans/` - Generated action plans
- `/Pending_Approval/` - Actions awaiting human approval
- `/Approved/` - Approved actions ready to execute
- `/Done/` - Completed tasks
- `/In_Progress/` - Tasks currently being processed
- `/Logs/` - Audit logs (JSON per day)
- `/Briefings/` - CEO weekly briefings
- `/Accounting/` - Financial records and Odoo reports

## Rules
- Follow Company_Handbook.md for all decisions
- NEVER auto-approve payments to new recipients
- NEVER send emails without checking DRY_RUN mode
- Always log actions to audit trail
- Sensitive actions go to /Pending_Approval/ first

## Stop Hook (Ralph Wiggum Pattern)
Before marking any task as "done", verify:
1. All checklist items are completed (no `- [ ]` remaining)
2. No pending approval files exist for the task
3. No unresolved errors
4. Plan status is no longer "active"

```bash
python src/orchestrator/ralph_wiggum.py ./AI_Employee_Vault --stop-hook {task_file}
```
Exit code 0 = done, Exit code 1 = not done yet.

## MCP Servers
- `email-mcp`: Gmail integration (send, draft, search)
- `odoo-mcp`: Odoo Community accounting (invoices, payments, reports)
- `filesystem`: Obsidian vault file access
- `browser`: Headless browser automation

## Running
```bash
python run.py
```
Dashboard at http://localhost:8888

## Skills
All AI functionality is implemented as Agent Skills in `./src/skills/`:
- `ceo_briefing.py` - Weekly CEO briefing generator
- `audit_logic.py` - Financial audit and anomaly detection
- `linkedin_poster.py` - LinkedIn auto-posting with HITL
- `social_media.py` - Facebook, Instagram, Twitter integration
- `reasoning_loop.py` - Read-Think-Plan-Act cycle

## Error Recovery
- Circuit breakers per service (auto-open after 5 failures, retry after 60s)
- Dead Letter Queue for unprocessable items
- Health checks with auto-recovery
- Escalation files for max-iteration tasks
