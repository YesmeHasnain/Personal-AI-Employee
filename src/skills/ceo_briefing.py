"""CEO Briefing Generator - Creates weekly Monday Morning briefings."""

import json
from pathlib import Path
from datetime import datetime, timedelta


SUBSCRIPTION_PATTERNS = {
    "netflix.com": "Netflix",
    "spotify.com": "Spotify",
    "adobe.com": "Adobe Creative Cloud",
    "notion.so": "Notion",
    "slack.com": "Slack",
    "github.com": "GitHub",
    "figma.com": "Figma",
    "openai.com": "OpenAI",
    "anthropic.com": "Anthropic",
    "aws.amazon.com": "AWS",
    "digitalocean.com": "DigitalOcean",
    "heroku.com": "Heroku",
    "vercel.com": "Vercel",
    "zoom.us": "Zoom",
}


def analyze_transaction(transaction: dict) -> dict | None:
    description = transaction.get("description", "").lower()
    for pattern, name in SUBSCRIPTION_PATTERNS.items():
        if pattern in description:
            return {
                "type": "subscription",
                "name": name,
                "amount": transaction.get("amount", 0),
                "date": transaction.get("date", ""),
            }
    return None


def get_completed_tasks(vault_path: str, days: int = 7) -> list:
    done_path = Path(vault_path) / "Done"
    cutoff = datetime.now() - timedelta(days=days)
    tasks = []
    if done_path.exists():
        for f in done_path.glob("*.md"):
            if datetime.fromtimestamp(f.stat().st_mtime) > cutoff:
                tasks.append({
                    "name": f.stem,
                    "completed": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
                })
    return tasks


def get_pending_tasks(vault_path: str) -> list:
    needs_action = Path(vault_path) / "Needs_Action"
    tasks = []
    if needs_action.exists():
        for f in needs_action.rglob("*.md"):
            tasks.append({
                "name": f.stem,
                "age_hours": (datetime.now() - datetime.fromtimestamp(f.stat().st_mtime)).total_seconds() / 3600,
            })
    return tasks


def identify_bottlenecks(vault_path: str) -> list:
    bottlenecks = []
    pending = get_pending_tasks(vault_path)
    for task in pending:
        if task["age_hours"] > 48:
            bottlenecks.append({
                "task": task["name"],
                "age_hours": round(task["age_hours"], 1),
                "severity": "high" if task["age_hours"] > 96 else "medium",
            })
    return sorted(bottlenecks, key=lambda x: x["age_hours"], reverse=True)


def get_audit_stats(vault_path: str, days: int = 7) -> dict:
    logs_path = Path(vault_path) / "Logs"
    stats = {"total_actions": 0, "errors": 0, "approvals": 0, "by_type": {}}

    for i in range(days):
        date = datetime.now() - timedelta(days=i)
        log_file = logs_path / f"{date.strftime('%Y-%m-%d')}.json"
        if log_file.exists():
            try:
                logs = json.loads(log_file.read_text(encoding="utf-8"))
                for log in logs:
                    stats["total_actions"] += 1
                    action = log.get("action_type", "unknown")
                    stats["by_type"][action] = stats["by_type"].get(action, 0) + 1
                    if log.get("result") == "error":
                        stats["errors"] += 1
                    if log.get("approval_status") == "approved":
                        stats["approvals"] += 1
            except Exception:
                pass
    return stats


def generate_briefing(vault_path: str) -> str:
    now = datetime.now()
    week_start = now - timedelta(days=7)

    completed = get_completed_tasks(vault_path)
    bottlenecks = identify_bottlenecks(vault_path)
    audit_stats = get_audit_stats(vault_path)

    completed_list = "\n".join(
        f"- [x] {t['name']}" for t in completed
    ) or "- _No tasks completed this week_"

    bottleneck_rows = ""
    if bottlenecks:
        bottleneck_rows = "| Task | Age (hours) | Severity |\n|------|------------|----------|\n"
        bottleneck_rows += "\n".join(
            f"| {b['task']} | {b['age_hours']}h | {b['severity']} |" for b in bottlenecks
        )
    else:
        bottleneck_rows = "_No bottlenecks detected_"

    suggestions = []
    if audit_stats["errors"] > 5:
        suggestions.append(f"- **High error rate**: {audit_stats['errors']} errors this week. Review error logs.")
    if len(bottlenecks) > 3:
        suggestions.append(f"- **Task backlog**: {len(bottlenecks)} overdue tasks. Consider prioritization.")
    if not suggestions:
        suggestions.append("- System operating normally. No critical issues detected.")

    briefing = f"""---
generated: {now.isoformat()}
period: {week_start.strftime('%Y-%m-%d')} to {now.strftime('%Y-%m-%d')}
type: ceo_briefing
---

# Monday Morning CEO Briefing

## Executive Summary
Weekly report covering {week_start.strftime('%b %d')} - {now.strftime('%b %d, %Y')}.
{len(completed)} tasks completed, {len(bottlenecks)} bottlenecks identified.

## Completed Tasks
{completed_list}

## Bottlenecks
{bottleneck_rows}

## System Health
- **Total Actions**: {audit_stats['total_actions']}
- **Errors**: {audit_stats['errors']}
- **Approvals Processed**: {audit_stats['approvals']}

## Proactive Suggestions
{chr(10).join(suggestions)}

## Upcoming Week Focus
- [ ] Review and resolve bottleneck tasks
- [ ] Check subscription costs
- [ ] Update Business_Goals.md
- [ ] Review AI decision accuracy

---
*Generated by AI Employee v1.0 at {now.strftime('%Y-%m-%d %H:%M:%S')}*
"""
    return briefing


def save_briefing(vault_path: str) -> Path:
    briefing = generate_briefing(vault_path)
    briefings_path = Path(vault_path) / "Briefings"
    briefings_path.mkdir(parents=True, exist_ok=True)

    filename = f"{datetime.now().strftime('%Y-%m-%d')}_Monday_Briefing.md"
    filepath = briefings_path / filename
    filepath.write_text(briefing, encoding="utf-8")
    return filepath


if __name__ == "__main__":
    import sys
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    path = save_briefing(vault)
    print(f"Briefing saved to: {path}")
