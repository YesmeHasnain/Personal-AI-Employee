"""Reasoning Loop - Auto-generates Plan.md files from Needs_Action items.

This implements the Read -> Think -> Plan -> Act cycle:
1. Read: Scans /Needs_Action for pending items
2. Think: Analyzes each item and determines required actions
3. Plan: Creates a Plan.md with actionable steps
4. Act: Moves items to /In_Progress and triggers actions
"""

import json
import shutil
from pathlib import Path
from datetime import datetime
import logging

logger = logging.getLogger("ReasoningLoop")


# Action templates based on item type
ACTION_TEMPLATES = {
    "email": {
        "high": [
            "Read and understand the email content",
            "Check Company_Handbook.md for reply guidelines",
            "Draft a professional reply",
            "REQUIRES APPROVAL: Send reply via Email MCP",
            "Log the interaction in audit trail",
            "Move task to /Done",
        ],
        "normal": [
            "Read the email content",
            "Categorize: [info/action-needed/spam]",
            "If action needed, draft reply",
            "Archive or move to /Done",
        ],
    },
    "whatsapp": {
        "critical": [
            "URGENT: Read message immediately",
            "Check if payment/invoice related",
            "Check Company_Handbook.md for response rules",
            "Draft immediate response",
            "REQUIRES APPROVAL: Send reply via WhatsApp MCP",
            "Create follow-up task if needed",
            "Log interaction",
        ],
        "high": [
            "Read WhatsApp message",
            "Identify keywords and intent",
            "Draft appropriate response",
            "REQUIRES APPROVAL: Send reply",
            "Move to /Done",
        ],
    },
    "file_drop": {
        "normal": [
            "Identify file type and contents",
            "Categorize the file",
            "Extract relevant data if applicable",
            "Move to appropriate project folder",
            "Update Dashboard.md",
        ],
    },
    "social_post": {
        "normal": [
            "Review post content for brand guidelines",
            "Check Company_Handbook.md for social rules",
            "REQUIRES APPROVAL: Publish to platform",
            "Log the post",
        ],
    },
    "payment": {
        "high": [
            "CRITICAL: Verify payment details",
            "Check recipient against known contacts",
            "Verify amount against Business_Goals.md budgets",
            "REQUIRES APPROVAL: All payments require human approval",
            "Log transaction in /Accounting/Current_Month.md",
        ],
    },
}


def parse_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from markdown file."""
    metadata = {}
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].strip().split("\n"):
                if ":" in line:
                    key, value = line.split(":", 1)
                    metadata[key.strip()] = value.strip()
    return metadata


def analyze_item(filepath: Path) -> dict:
    """Analyze a Needs_Action item and determine required actions."""
    content = filepath.read_text(encoding="utf-8")
    metadata = parse_frontmatter(content)

    item_type = metadata.get("type", "unknown")
    priority = metadata.get("priority", "normal")
    source = metadata.get("source", "unknown")
    subject = metadata.get("subject", filepath.stem)

    # Determine actions based on type and priority
    type_templates = ACTION_TEMPLATES.get(item_type, ACTION_TEMPLATES.get("file_drop", {}))
    actions = type_templates.get(priority, type_templates.get("normal", ["Process this item manually"]))

    # Check if approval is needed
    needs_approval = any("REQUIRES APPROVAL" in a for a in actions)

    # Estimate complexity
    complexity = "simple"
    if len(actions) > 4:
        complexity = "moderate"
    if needs_approval:
        complexity = "complex"

    return {
        "filepath": filepath,
        "type": item_type,
        "priority": priority,
        "source": source,
        "subject": subject,
        "actions": actions,
        "needs_approval": needs_approval,
        "complexity": complexity,
        "content_preview": content[:300],
    }


def create_plan(vault_path: str, analysis: dict) -> Path:
    """Create a Plan.md file from analysis results."""
    vault = Path(vault_path)
    plans_dir = vault / "Plans"
    plans_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now()
    actions_md = "\n".join(f"- [ ] {action}" for action in analysis["actions"])

    approval_section = ""
    if analysis["needs_approval"]:
        approval_section = """
## Approval Required
This plan contains actions that require human approval.
Approval files will be created in /Pending_Approval/ when ready.
"""

    plan_content = f"""---
created: {timestamp.isoformat()}
source_file: {analysis['filepath'].name}
type: {analysis['type']}
priority: {analysis['priority']}
complexity: {analysis['complexity']}
needs_approval: {analysis['needs_approval']}
status: active
---

# Plan: {analysis['subject']}

## Objective
Process {analysis['type']} item from {analysis['source']}: {analysis['subject']}

## Source Item
- **File**: {analysis['filepath'].name}
- **Type**: {analysis['type']}
- **Priority**: {analysis['priority']}
- **Detected**: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}

## Content Preview
{analysis['content_preview'][:200]}...

## Action Steps
{actions_md}
{approval_section}
## Status
- Created: {timestamp.strftime('%Y-%m-%d %H:%M')}
- Status: Active
- Assigned to: AI Employee

---
*Plan auto-generated by AI Employee Reasoning Loop*
"""

    safe_name = "".join(c for c in analysis["subject"] if c.isalnum() or c in (" ", "_", "-")).strip()[:50]
    filename = f"PLAN_{safe_name}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
    plan_path = plans_dir / filename
    plan_path.write_text(plan_content, encoding="utf-8")
    logger.info(f"Plan created: {filename}")
    return plan_path


def move_to_in_progress(vault_path: str, filepath: Path) -> Path:
    """Move item from Needs_Action to In_Progress (claim-by-move)."""
    vault = Path(vault_path)
    in_progress = vault / "In_Progress" / "local_agent"
    in_progress.mkdir(parents=True, exist_ok=True)

    dest = in_progress / filepath.name
    try:
        shutil.move(str(filepath), str(dest))
        logger.info(f"Claimed: {filepath.name} -> In_Progress/local_agent/")
        return dest
    except Exception as e:
        logger.error(f"Failed to move {filepath.name}: {e}")
        return filepath


def create_approval_request(vault_path: str, analysis: dict) -> Path | None:
    """If plan needs approval, create approval request file."""
    if not analysis["needs_approval"]:
        return None

    vault = Path(vault_path)
    approval_dir = vault / "Pending_Approval"
    approval_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now()
    approval_actions = [a for a in analysis["actions"] if "REQUIRES APPROVAL" in a]

    content = f"""---
type: approval_request
action: {analysis['type']}_processing
source: {analysis['filepath'].name}
priority: {analysis['priority']}
created: {timestamp.isoformat()}
expires: {(timestamp.replace(hour=timestamp.hour + 24) if timestamp.hour < 24 else timestamp).isoformat()}
status: pending
---

## Approval Required

**Task**: {analysis['subject']}
**Type**: {analysis['type']}
**Priority**: {analysis['priority']}

### Actions Requiring Approval
{chr(10).join(f'- {a}' for a in approval_actions)}

### Context
{analysis['content_preview'][:200]}

## To Approve
Move this file to /Approved folder.

## To Reject
Move this file to /Rejected folder.
"""

    filename = f"APPROVAL_{analysis['type'].upper()}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
    filepath = approval_dir / filename
    filepath.write_text(content, encoding="utf-8")
    return filepath


def process_needs_action(vault_path: str) -> list:
    """Main reasoning loop - process all items in Needs_Action."""
    vault = Path(vault_path)
    needs_action = vault / "Needs_Action"

    if not needs_action.exists():
        return []

    results = []
    items = list(needs_action.rglob("*.md"))

    if not items:
        logger.info("No items in Needs_Action")
        return results

    logger.info(f"Processing {len(items)} items from Needs_Action")

    for item_path in items:
        try:
            # Step 1: Analyze
            analysis = analyze_item(item_path)
            logger.info(f"Analyzed: {item_path.name} -> type={analysis['type']}, priority={analysis['priority']}")

            # Step 2: Create Plan
            plan_path = create_plan(vault_path, analysis)

            # Step 3: Create approval request if needed
            approval_path = create_approval_request(vault_path, analysis)

            # Step 4: Move to In_Progress
            moved_path = move_to_in_progress(vault_path, item_path)

            results.append({
                "item": item_path.name,
                "plan": plan_path.name,
                "approval": approval_path.name if approval_path else None,
                "status": "planned",
            })

        except Exception as e:
            logger.error(f"Error processing {item_path.name}: {e}")
            results.append({"item": item_path.name, "error": str(e)})

    return results


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"
    results = process_needs_action(vault)
    print(json.dumps(results, indent=2))
