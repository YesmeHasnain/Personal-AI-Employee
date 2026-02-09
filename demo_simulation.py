"""
Live Demo Simulation - Creates realistic tasks that flow through the AI Employee pipeline.
Shows the full cycle on the dashboard: Inbox -> Needs_Action -> Plans -> Approval -> Done
"""

import os
import sys
import json
import time
import random
import shutil
import threading
import logging
from pathlib import Path
from datetime import datetime, timedelta

# Load environment
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger("DemoSim")

VAULT = Path(os.getenv("VAULT_PATH", "./AI_Employee_Vault"))

# Ensure all folders exist
FOLDERS = [
    "Inbox", "Needs_Action", "Needs_Action/email", "Needs_Action/whatsapp",
    "Needs_Action/files", "Plans", "Pending_Approval", "Approved",
    "Rejected", "Done", "In_Progress", "In_Progress/local_agent",
    "Logs", "Briefings", "Accounting", "Signals"
]
for f in FOLDERS:
    (VAULT / f).mkdir(parents=True, exist_ok=True)


# ============================================================
#  DEMO SCENARIOS - Realistic business tasks
# ============================================================

DEMO_EMAILS = [
    {
        "from": "ahmed.khan@techsolutions.pk",
        "subject": "Partnership Proposal - AI Integration",
        "body": "Dear Team,\n\nWe are interested in integrating your AI solutions into our enterprise platform. Can we schedule a meeting next week?\n\nBest regards,\nAhmed Khan\nCTO, Tech Solutions Pakistan",
        "priority": "high",
    },
    {
        "from": "billing@cloudhost.com",
        "subject": "Invoice #INV-2026-0847 - Monthly Hosting",
        "body": "Your monthly hosting invoice of $249.99 is due on Feb 15, 2026.\n\nPlan: Enterprise Pro\nServers: 3x High Performance\nStorage: 500GB SSD\n\nPay at: https://billing.cloudhost.com/pay",
        "priority": "normal",
    },
    {
        "from": "sarah.dev@freelancer.com",
        "subject": "Project Milestone Completed - Mobile App v2.1",
        "body": "Hi,\n\nI've completed the mobile app redesign milestone. All screens are responsive and tested on iOS/Android.\n\nDeliverables:\n- 12 redesigned screens\n- Dark mode support\n- Performance improvements (40% faster load)\n\nPlease review and approve the milestone payment of $1,500.\n\nThanks,\nSarah",
        "priority": "high",
    },
]

DEMO_WHATSAPP = [
    {
        "from": "Client - Usman (03001234567)",
        "message": "Bhai payment bhej di hai 50,000 PKR. Receipt attach kar raha hoon. Project ka next phase kab start hoga?",
        "priority": "critical",
    },
    {
        "from": "Supplier - Ali Textiles (03219876543)",
        "message": "Order #456 ready hai. Delivery kal kar dein? Total amount: 125,000 PKR. Confirm karein.",
        "priority": "high",
    },
]

DEMO_SOCIAL_POSTS = [
    {
        "platform": "linkedin",
        "content": "Excited to announce our AI Employee system is now live! Automating business operations with Claude Code + Obsidian. #AI #Automation #FutureOfWork",
        "priority": "normal",
    },
    {
        "platform": "twitter",
        "content": "Just deployed our Personal AI Employee - handles emails, social media, invoicing & more autonomously. The future is here! #AIEmployee #ClaudeCode",
        "priority": "normal",
    },
]

DEMO_PAYMENTS = [
    {
        "type": "incoming",
        "from": "Client ABC Corp",
        "amount": "$5,000",
        "reference": "Project Phase 2 Payment",
        "priority": "high",
    },
    {
        "type": "outgoing",
        "to": "AWS Cloud Services",
        "amount": "$380",
        "reference": "Monthly Infrastructure",
        "priority": "normal",
    },
]


# ============================================================
#  TASK GENERATORS
# ============================================================

def create_email_task(email_data: dict) -> str:
    """Create an email task in Needs_Action."""
    timestamp = datetime.now()
    filename = f"EMAIL_{timestamp.strftime('%Y%m%d_%H%M%S')}_{random.randint(100,999)}.md"

    content = f"""---
type: email
priority: {email_data['priority']}
source: gmail_watcher
from: {email_data['from']}
subject: {email_data['subject']}
received: {timestamp.isoformat()}
status: new
---

# Email: {email_data['subject']}

**From:** {email_data['from']}
**Date:** {timestamp.strftime('%Y-%m-%d %H:%M')}
**Priority:** {email_data['priority'].upper()}

## Content
{email_data['body']}

## Action Items
- [ ] Read and understand the email content
- [ ] Check Company_Handbook.md for reply guidelines
- [ ] Draft a professional reply
- [ ] REQUIRES APPROVAL: Send reply via Email MCP
- [ ] Log the interaction in audit trail
"""
    filepath = VAULT / "Needs_Action" / "email" / filename
    filepath.write_text(content, encoding="utf-8")
    return filename


def create_whatsapp_task(msg_data: dict) -> str:
    """Create a WhatsApp task in Needs_Action."""
    timestamp = datetime.now()
    filename = f"WHATSAPP_{timestamp.strftime('%Y%m%d_%H%M%S')}_{random.randint(100,999)}.md"

    content = f"""---
type: whatsapp
priority: {msg_data['priority']}
source: whatsapp_watcher
from: {msg_data['from']}
received: {timestamp.isoformat()}
status: new
---

# WhatsApp Message

**From:** {msg_data['from']}
**Time:** {timestamp.strftime('%Y-%m-%d %H:%M')}
**Priority:** {msg_data['priority'].upper()}

## Message
{msg_data['message']}

## Action Items
- [ ] Read message immediately
- [ ] Check if payment/invoice related
- [ ] Check Company_Handbook.md for response rules
- [ ] Draft appropriate response
- [ ] REQUIRES APPROVAL: Send reply via WhatsApp
- [ ] Create follow-up task if needed
"""
    filepath = VAULT / "Needs_Action" / "whatsapp" / filename
    filepath.write_text(content, encoding="utf-8")
    return filename


def create_social_task(post_data: dict) -> str:
    """Create a social media task."""
    timestamp = datetime.now()
    filename = f"SOCIAL_{post_data['platform'].upper()}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"

    content = f"""---
type: social_post
platform: {post_data['platform']}
priority: {post_data['priority']}
source: ai_content_generator
created: {timestamp.isoformat()}
status: pending_approval
---

## {post_data['platform'].title()} Post

{post_data['content']}

## Checklist
- [ ] Review post content for brand guidelines
- [ ] Check Company_Handbook.md for social rules
- [ ] REQUIRES APPROVAL: Publish to {post_data['platform']}
- [ ] Log the post

## To Approve
Move this file to /Approved folder.
"""
    filepath = VAULT / "Pending_Approval" / filename
    filepath.write_text(content, encoding="utf-8")
    return filename


def create_payment_task(payment_data: dict) -> str:
    """Create a payment task."""
    timestamp = datetime.now()
    direction = "IN" if payment_data['type'] == 'incoming' else 'OUT'
    filename = f"PAYMENT_{direction}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"

    party = payment_data.get('from', payment_data.get('to', 'Unknown'))
    content = f"""---
type: payment
priority: {payment_data['priority']}
source: accounting_system
direction: {payment_data['type']}
amount: {payment_data['amount']}
party: {party}
created: {timestamp.isoformat()}
status: pending_approval
---

## Payment {'Received' if payment_data['type'] == 'incoming' else 'Request'}

**{'From' if payment_data['type'] == 'incoming' else 'To'}:** {party}
**Amount:** {payment_data['amount']}
**Reference:** {payment_data['reference']}
**Date:** {timestamp.strftime('%Y-%m-%d')}

## Verification Checklist
- [ ] Verify payment details
- [ ] Check recipient against known contacts
- [ ] Verify amount against Business_Goals.md budgets
- [ ] REQUIRES APPROVAL: All payments require human approval
- [ ] Log transaction in /Accounting/Current_Month.md

## To Approve
Move this file to /Approved folder.
"""
    filepath = VAULT / "Pending_Approval" / filename
    filepath.write_text(content, encoding="utf-8")
    return filename


def create_plan(source_file: str, task_type: str, subject: str) -> str:
    """Create a Plan.md for a task."""
    timestamp = datetime.now()

    steps = {
        "email": [
            "- [x] Analyze email content and intent",
            "- [x] Check sender against known contacts",
            "- [x] Determine response priority",
            "- [ ] Draft professional reply",
            "- [ ] REQUIRES APPROVAL: Send via Email MCP",
            "- [ ] Archive original and log interaction",
        ],
        "whatsapp": [
            "- [x] Read and understand message",
            "- [x] Detect keywords: payment, urgent, delivery",
            "- [x] Check Company_Handbook.md rules",
            "- [ ] Draft response in appropriate language",
            "- [ ] REQUIRES APPROVAL: Send reply",
            "- [ ] Create follow-up task if needed",
        ],
    }

    actions = "\n".join(steps.get(task_type, steps["email"]))
    safe_name = "".join(c for c in subject if c.isalnum() or c in (" ", "_", "-")).strip()[:40]
    filename = f"PLAN_{safe_name}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"

    content = f"""---
created: {timestamp.isoformat()}
source_file: {source_file}
type: {task_type}
priority: high
complexity: moderate
needs_approval: true
status: active
---

# Plan: {subject}

## Objective
Process {task_type} item: {subject}

## Source
- **File**: {source_file}
- **Type**: {task_type}
- **Detected**: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}

## Action Steps
{actions}

## Approval Required
This plan contains actions that require human approval.
Approval files will be created in /Pending_Approval/ when ready.

## Status
- Created: {timestamp.strftime('%Y-%m-%d %H:%M')}
- Status: Active
- Assigned to: AI Employee

---
*Plan auto-generated by AI Employee Reasoning Loop*
"""
    filepath = VAULT / "Plans" / filename
    filepath.write_text(content, encoding="utf-8")
    return filename


def log_activity(action: str, target: str, result: str = "success"):
    """Log to the audit trail."""
    log_dir = VAULT / "Logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    today = datetime.now().strftime("%Y-%m-%d")
    log_file = log_dir / f"{today}.json"

    logs = []
    if log_file.exists():
        try:
            logs = json.loads(log_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    logs.append({
        "timestamp": datetime.now().isoformat(),
        "action_type": action,
        "actor": "ai_employee",
        "target": target,
        "parameters": {},
        "approval_status": "auto",
        "approved_by": "system",
        "result": result,
        "notes": f"Demo simulation - {action}",
    })

    log_file.write_text(json.dumps(logs, indent=2), encoding="utf-8")


def move_to_in_progress(source_dir: str, filename: str):
    """Move a file to In_Progress."""
    source = VAULT / source_dir / filename
    dest_dir = VAULT / "In_Progress" / "local_agent"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    if source.exists():
        shutil.move(str(source), str(dest))
    return dest


def move_to_done(filename: str):
    """Move a file from In_Progress to Done."""
    source = VAULT / "In_Progress" / "local_agent" / filename
    dest = VAULT / "Done" / filename
    if source.exists():
        shutil.move(str(source), str(dest))
    # Also check Pending_Approval
    source2 = VAULT / "Pending_Approval" / filename
    if source2.exists():
        shutil.move(str(source2), str(dest))


def update_accounting(payment_type: str, amount: str, party: str, ref: str):
    """Update the accounting ledger."""
    acc_file = VAULT / "Accounting" / "Current_Month.md"
    timestamp = datetime.now()

    entry = f"\n| {timestamp.strftime('%Y-%m-%d')} | {ref} | {party} | {'Income' if payment_type == 'incoming' else 'Expense'} | {amount} |"

    if acc_file.exists():
        content = acc_file.read_text(encoding="utf-8")
        content += entry
        acc_file.write_text(content, encoding="utf-8")


# ============================================================
#  MAIN SIMULATION LOOP
# ============================================================

def run_simulation():
    print("")
    print("  ======================================================")
    print("  |                                                    |")
    print("  |     AI EMPLOYEE - LIVE DEMO SIMULATION             |")
    print("  |     Watch the dashboard come alive!                |")
    print("  |                                                    |")
    print("  |     Dashboard: http://localhost:8888                |")
    print("  |                                                    |")
    print("  ======================================================")
    print("")
    print("  [!] Open http://localhost:8888 in your browser NOW!")
    print("  [!] Watch tasks flow through the system in real-time")
    print("")

    time.sleep(3)

    # ── Phase 1: Emails arrive ──────────────────────────
    print("\n  === PHASE 1: Incoming Emails ===")
    for i, email in enumerate(DEMO_EMAILS):
        print(f"  [{i+1}/3] New email from {email['from']}: {email['subject']}")
        fname = create_email_task(email)
        log_activity("email_received", email['from'])
        time.sleep(2)

    print("  >> 3 emails landed in Needs_Action/email/")
    time.sleep(3)

    # ── Phase 2: WhatsApp messages ──────────────────────
    print("\n  === PHASE 2: WhatsApp Messages ===")
    for i, msg in enumerate(DEMO_WHATSAPP):
        print(f"  [{i+1}/2] WhatsApp from {msg['from']}")
        fname = create_whatsapp_task(msg)
        log_activity("whatsapp_received", msg['from'])
        time.sleep(2)

    print("  >> 2 WhatsApp messages in Needs_Action/whatsapp/")
    time.sleep(3)

    # ── Phase 3: Reasoning Loop processes tasks ─────────
    print("\n  === PHASE 3: AI Reasoning Loop ===")
    print("  >> Analyzing tasks and creating plans...")

    email_files = list((VAULT / "Needs_Action" / "email").glob("EMAIL_*.md"))
    wa_files = list((VAULT / "Needs_Action" / "whatsapp").glob("WHATSAPP_*.md"))

    for f in email_files:
        subject = f.stem.replace("_", " ")
        plan = create_plan(f.name, "email", f"Process email: {subject}")
        print(f"  [PLAN] Created plan for: {f.name}")
        log_activity("plan_created", f.name)
        move_to_in_progress("Needs_Action/email", f.name)
        print(f"  [MOVE] {f.name} -> In_Progress/")
        log_activity("task_claimed", f.name)
        time.sleep(1.5)

    for f in wa_files:
        plan = create_plan(f.name, "whatsapp", f"Process WhatsApp: {f.stem}")
        print(f"  [PLAN] Created plan for: {f.name}")
        log_activity("plan_created", f.name)
        move_to_in_progress("Needs_Action/whatsapp", f.name)
        print(f"  [MOVE] {f.name} -> In_Progress/")
        log_activity("task_claimed", f.name)
        time.sleep(1.5)

    time.sleep(3)

    # ── Phase 4: Social Media Posts ─────────────────────
    print("\n  === PHASE 4: Social Media Posts ===")
    for post in DEMO_SOCIAL_POSTS:
        fname = create_social_task(post)
        print(f"  [SOCIAL] {post['platform'].title()} post queued for approval")
        log_activity("social_post_queued", post['platform'])
        time.sleep(2)

    time.sleep(2)

    # ── Phase 5: Payment Processing ─────────────────────
    print("\n  === PHASE 5: Payment Alerts ===")
    for payment in DEMO_PAYMENTS:
        fname = create_payment_task(payment)
        party = payment.get('from', payment.get('to'))
        print(f"  [PAYMENT] {payment['type'].upper()} {payment['amount']} - {party}")
        log_activity("payment_detected", party)
        update_accounting(payment['type'], payment['amount'], party, payment['reference'])
        time.sleep(2)

    time.sleep(3)

    # ── Phase 6: Auto-complete some tasks ───────────────
    print("\n  === PHASE 6: Completing Tasks ===")
    in_progress_files = list((VAULT / "In_Progress" / "local_agent").glob("*.md"))
    completed = 0
    for f in in_progress_files[:3]:  # Complete first 3 tasks
        # Update content to mark items done
        content = f.read_text(encoding="utf-8")
        content = content.replace("- [ ] Read and understand", "- [x] Read and understand")
        content = content.replace("- [ ] Read message", "- [x] Read message")
        content = content.replace("- [ ] Check Company_Handbook", "- [x] Check Company_Handbook")
        content = content.replace("- [ ] Analyze email", "- [x] Analyze email")
        content = content.replace("- [ ] Detect keywords", "- [x] Detect keywords")
        content = content.replace("- [ ] Read and understand", "- [x] Read and understand")
        content = content.replace("- [ ] Check sender", "- [x] Check sender")
        content = content.replace("- [ ] Determine response", "- [x] Determine response")
        content = content.replace("status: new", "status: completed")
        f.write_text(content, encoding="utf-8")

        move_to_done(f.name)
        print(f"  [DONE] Completed: {f.name}")
        log_activity("task_completed", f.name)
        completed += 1
        time.sleep(1.5)

    time.sleep(2)

    # ── Phase 7: Generate briefing ──────────────────────
    print("\n  === PHASE 7: CEO Briefing ===")
    briefing_content = f"""---
generated: {datetime.now().isoformat()}
type: ceo_briefing
period: daily
---

# CEO Daily Briefing - {datetime.now().strftime('%A, %B %d, %Y')}

## Executive Summary
Your AI Employee processed **7 items** today across email, WhatsApp, social media, and payments.

## Email Activity
- **3 emails** received and processed
- Partnership proposal from Tech Solutions Pakistan (HIGH PRIORITY)
- Hosting invoice $249.99 due Feb 15
- Freelancer milestone completed - $1,500 payment pending approval

## WhatsApp Activity
- **2 messages** received
- Payment confirmation: 50,000 PKR received from Client Usman
- Supplier delivery confirmation pending for Order #456

## Financial Summary
| Type | Count | Total |
|------|-------|-------|
| Incoming | 1 | $5,000 |
| Outgoing | 1 | $380 |
| Pending Approval | 1 | $1,500 |
| **Net** | | **$4,620** |

## Social Media
- 2 posts queued for approval (LinkedIn, Twitter)
- Content: AI Employee launch announcement

## Pending Approvals ({2 + len(DEMO_PAYMENTS)} items)
1. LinkedIn post - AI Employee announcement
2. Twitter post - Launch announcement
3. Payment: $5,000 from Client ABC Corp
4. Payment: $380 to AWS Cloud Services

## Action Required
- [ ] Review and approve/reject pending items
- [ ] Respond to partnership proposal from Ahmed Khan
- [ ] Approve freelancer milestone payment ($1,500)
- [ ] Confirm supplier delivery for Order #456

## System Health
- All watchers: ACTIVE
- Circuit breakers: ALL CLOSED (healthy)
- Error rate: 0%
- Uptime: 99.9%

---
*Generated by AI Employee CEO Briefing System*
"""
    briefing_file = VAULT / "Briefings" / f"{datetime.now().strftime('%Y-%m-%d')}_Daily_Briefing.md"
    briefing_file.write_text(briefing_content, encoding="utf-8")
    print(f"  [BRIEFING] Daily CEO briefing generated")
    log_activity("briefing_generated", "daily_briefing")

    time.sleep(2)

    # ── Summary ─────────────────────────────────────────
    needs_action = len(list((VAULT / "Needs_Action").rglob("*.md")))
    in_progress = len(list((VAULT / "In_Progress").rglob("*.md")))
    pending = len(list((VAULT / "Pending_Approval").glob("*.md")))
    done = len(list((VAULT / "Done").glob("*.md")))
    plans = len(list((VAULT / "Plans").glob("*.md")))

    print("")
    print("  ======================================================")
    print("  |           SIMULATION COMPLETE!                     |")
    print("  ======================================================")
    print(f"  |  Tasks Processed  : 7                              |")
    print(f"  |  Plans Created    : {plans:<35}|")
    print(f"  |  Pending Approval : {pending:<35}|")
    print(f"  |  Completed        : {done:<35}|")
    print(f"  |  In Progress      : {in_progress:<35}|")
    print("  |                                                    |")
    print("  |  >> Check dashboard: http://localhost:8888          |")
    print("  |  >> Go to 'Approvals' to approve/reject items      |")
    print("  |  >> Go to 'CEO Briefings' to see the report        |")
    print("  |  >> Go to 'Activity Log' to see all actions        |")
    print("  ======================================================")
    print("")


if __name__ == "__main__":
    run_simulation()
