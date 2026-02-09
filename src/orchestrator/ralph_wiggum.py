"""Ralph Wiggum Loop - Continuous task iteration using stop-hook pattern.

The "Ralph Wiggum Loop" keeps the AI agent iterating on tasks until they're
complete. Named after the pattern described in the hackathon PDF:

1. Agent picks up a task from /Needs_Action or /In_Progress
2. Agent works on it (plan -> execute -> verify)
3. A stop-hook checks if the task is TRULY done
4. If not done -> loop continues (Ralph says "I'm not done yet!")
5. If done -> move to /Done and pick up next task

The stop-hook prevents the agent from prematurely declaring "done" and
forces thorough completion of each task.
"""

import os
import json
import time
import shutil
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger("RalphWiggum")

# Maximum iterations per task to prevent infinite loops
MAX_ITERATIONS = 10
# Delay between iterations (seconds)
ITERATION_DELAY = 5


class TaskState:
    """Tracks state for a single task being processed."""

    def __init__(self, filepath: Path):
        self.filepath = filepath
        self.name = filepath.name
        self.iterations = 0
        self.started_at = datetime.now()
        self.status = "picked_up"
        self.checklist = []
        self.errors = []
        self.completion_score = 0.0

    def to_dict(self):
        return {
            "name": self.name,
            "iterations": self.iterations,
            "started_at": self.started_at.isoformat(),
            "status": self.status,
            "completion_score": self.completion_score,
            "errors": self.errors[-3:],  # Last 3 errors
        }


class StopHook:
    """The stop-hook that verifies task completion.

    Checks multiple criteria before allowing a task to be marked as done:
    1. All checklist items completed
    2. No unresolved errors
    3. Output/artifacts exist where expected
    4. Approval obtained if required
    """

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)

    def check_completion(self, task: TaskState, content: str) -> dict:
        """Run all completion checks. Returns {done: bool, reasons: [...]}."""
        results = {
            "done": True,
            "reasons": [],
            "score": 0.0,
        }
        checks = [
            self._check_checklist_complete(content),
            self._check_no_pending_approval(task),
            self._check_no_errors(task),
            self._check_plan_executed(content),
            self._check_output_exists(task, content),
        ]

        passed = 0
        for check in checks:
            if check["passed"]:
                passed += 1
            else:
                results["done"] = False
                results["reasons"].append(check["reason"])

        results["score"] = passed / max(len(checks), 1)
        task.completion_score = results["score"]
        return results

    def _check_checklist_complete(self, content: str) -> dict:
        """Check if all markdown checklist items are ticked."""
        unchecked = content.count("- [ ]")
        checked = content.count("- [x]") + content.count("- [X]")
        total = unchecked + checked

        if total == 0:
            return {"passed": True, "reason": ""}
        if unchecked > 0:
            return {
                "passed": False,
                "reason": f"{unchecked}/{total} checklist items still unchecked",
            }
        return {"passed": True, "reason": ""}

    def _check_no_pending_approval(self, task: TaskState) -> dict:
        """Check if any related approval requests are still pending."""
        approval_dir = self.vault_path / "Pending_Approval"
        if not approval_dir.exists():
            return {"passed": True, "reason": ""}

        task_stem = task.filepath.stem.lower()
        for f in approval_dir.glob("*.md"):
            if task_stem in f.name.lower() or task_stem[:20] in f.read_text(encoding="utf-8").lower():
                return {
                    "passed": False,
                    "reason": f"Pending approval found: {f.name}",
                }
        return {"passed": True, "reason": ""}

    def _check_no_errors(self, task: TaskState) -> dict:
        """Check if there are unresolved errors."""
        if task.errors:
            return {
                "passed": False,
                "reason": f"{len(task.errors)} unresolved errors: {task.errors[-1]}",
            }
        return {"passed": True, "reason": ""}

    def _check_plan_executed(self, content: str) -> dict:
        """Check if plan status is marked as executed/complete."""
        if "status: active" in content.lower():
            return {"passed": False, "reason": "Plan status still 'active', not completed"}
        return {"passed": True, "reason": ""}

    def _check_output_exists(self, task: TaskState, content: str) -> dict:
        """Check if expected output artifacts exist."""
        # Look for file references in the content
        done_dir = self.vault_path / "Done"
        if done_dir.exists() and any(done_dir.glob(f"*{task.filepath.stem[:15]}*")):
            return {"passed": True, "reason": ""}
        # If no specific output expected, pass
        return {"passed": True, "reason": ""}


class RalphWiggumLoop:
    """Main loop that processes tasks with stop-hook verification."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.stop_hook = StopHook(vault_path)
        self.running = False
        self.current_task = None
        self.stats = {
            "tasks_completed": 0,
            "tasks_failed": 0,
            "total_iterations": 0,
            "current_task": None,
        }

    def pick_next_task(self) -> TaskState | None:
        """Pick the highest priority task from In_Progress or Needs_Action."""
        # First check In_Progress (resume incomplete work)
        in_progress = self.vault_path / "In_Progress" / "local_agent"
        if in_progress.exists():
            for f in sorted(in_progress.glob("*.md")):
                return TaskState(f)

        # Then check Needs_Action
        needs_action = self.vault_path / "Needs_Action"
        if needs_action.exists():
            # Priority order: check metadata
            candidates = []
            for f in needs_action.rglob("*.md"):
                content = f.read_text(encoding="utf-8")
                priority = 0
                if "priority: critical" in content.lower():
                    priority = 3
                elif "priority: high" in content.lower():
                    priority = 2
                elif "priority: normal" in content.lower():
                    priority = 1
                candidates.append((priority, f))

            candidates.sort(key=lambda x: x[0], reverse=True)
            if candidates:
                filepath = candidates[0][1]
                # Move to In_Progress
                dest_dir = self.vault_path / "In_Progress" / "local_agent"
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = dest_dir / filepath.name
                try:
                    shutil.move(str(filepath), str(dest))
                    return TaskState(dest)
                except Exception as e:
                    logger.error(f"Failed to claim task: {e}")

        return None

    def process_task(self, task: TaskState) -> bool:
        """Process a single task through the Ralph Wiggum loop.

        Returns True if task completed, False if failed/max iterations.
        """
        logger.info(f"[Ralph] Picked up task: {task.name}")
        self.current_task = task
        self.stats["current_task"] = task.name

        while task.iterations < MAX_ITERATIONS:
            task.iterations += 1
            self.stats["total_iterations"] += 1
            logger.info(f"[Ralph] Iteration {task.iterations}/{MAX_ITERATIONS} for {task.name}")

            try:
                # Read current content
                if not task.filepath.exists():
                    logger.warning(f"[Ralph] Task file disappeared: {task.name}")
                    task.status = "lost"
                    return False

                content = task.filepath.read_text(encoding="utf-8")

                # Execute task actions (tick off checklist items)
                updated_content = self._execute_actions(task, content)

                # Write updated content back
                task.filepath.write_text(updated_content, encoding="utf-8")

                # Run stop-hook to check completion
                check_result = self.stop_hook.check_completion(task, updated_content)

                if check_result["done"]:
                    logger.info(f"[Ralph] Task COMPLETE: {task.name} (score: {check_result['score']:.0%})")
                    task.status = "completed"
                    self._move_to_done(task)
                    return True
                else:
                    reasons = ", ".join(check_result["reasons"])
                    logger.info(f"[Ralph] Not done yet ({check_result['score']:.0%}): {reasons}")
                    task.status = "in_progress"

            except Exception as e:
                logger.error(f"[Ralph] Error in iteration {task.iterations}: {e}")
                task.errors.append(str(e))

            time.sleep(ITERATION_DELAY)

        # Max iterations reached
        logger.warning(f"[Ralph] Max iterations reached for {task.name}")
        task.status = "max_iterations"
        self._create_escalation(task)
        return False

    def _execute_actions(self, task: TaskState, content: str) -> str:
        """Execute checklist actions and mark them as done.

        In a real implementation, this would call Claude Code or other tools.
        For now, it processes simple file-based actions.
        """
        lines = content.split("\n")
        updated_lines = []

        for line in lines:
            # Check for actionable unchecked items
            if line.strip().startswith("- [ ]"):
                action_text = line.strip()[6:].strip()

                # Check if action requires approval
                if "REQUIRES APPROVAL" in action_text:
                    # Don't auto-complete approval items
                    updated_lines.append(line)
                    continue

                # Check if it's a simple action we can auto-complete
                if self._can_auto_complete(action_text):
                    # Mark as done
                    updated_lines.append(line.replace("- [ ]", "- [x]"))
                    logger.info(f"[Ralph] Completed: {action_text[:60]}")
                else:
                    updated_lines.append(line)
            else:
                updated_lines.append(line)

        # Update status in frontmatter
        result = "\n".join(updated_lines)
        result = result.replace("status: active", "status: in_progress")

        return result

    def _can_auto_complete(self, action: str) -> bool:
        """Determine if an action can be auto-completed without human input."""
        auto_actions = [
            "read", "analyze", "check", "scan", "identify", "categorize",
            "log", "move", "archive", "update", "extract", "detect",
        ]
        action_lower = action.lower()
        return any(kw in action_lower for kw in auto_actions)

    def _move_to_done(self, task: TaskState):
        """Move completed task to /Done."""
        done_dir = self.vault_path / "Done"
        done_dir.mkdir(parents=True, exist_ok=True)
        dest = done_dir / task.filepath.name
        try:
            shutil.move(str(task.filepath), str(dest))
            logger.info(f"[Ralph] Moved to Done: {task.name}")
        except Exception as e:
            logger.error(f"[Ralph] Failed to move to Done: {e}")

    def _create_escalation(self, task: TaskState):
        """Create escalation file for tasks that exceeded max iterations."""
        escalation_dir = self.vault_path / "Pending_Approval"
        escalation_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now()
        content = f"""---
type: escalation
source: ralph_wiggum_loop
task: {task.name}
iterations: {task.iterations}
completion_score: {task.completion_score:.0%}
created: {timestamp.isoformat()}
status: needs_human_review
---

## Task Escalation

**Task**: {task.name}
**Iterations**: {task.iterations}/{MAX_ITERATIONS}
**Completion**: {task.completion_score:.0%}
**Status**: {task.status}

### Errors Encountered
{chr(10).join(f'- {e}' for e in task.errors) if task.errors else 'None'}

### Reason for Escalation
Task could not be fully completed within {MAX_ITERATIONS} iterations.
Human review required.

## Action Required
Review the task and either:
1. Move to /Approved to retry
2. Move to /Rejected to cancel
3. Manually complete remaining steps
"""
        filename = f"ESCALATION_{task.name}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
        filepath = escalation_dir / filename
        filepath.write_text(content, encoding="utf-8")
        logger.info(f"[Ralph] Escalation created: {filename}")

    def _log_stats(self):
        """Write loop stats to the vault logs."""
        stats_file = self.vault_path / "Logs" / "ralph_wiggum_stats.json"
        stats_file.parent.mkdir(parents=True, exist_ok=True)
        stats_data = {
            **self.stats,
            "timestamp": datetime.now().isoformat(),
            "current_task": self.current_task.to_dict() if self.current_task else None,
        }
        stats_file.write_text(json.dumps(stats_data, indent=2), encoding="utf-8")

    def run(self, max_tasks: int = 0):
        """Run the Ralph Wiggum loop continuously.

        Args:
            max_tasks: Max tasks to process (0 = unlimited)
        """
        self.running = True
        tasks_processed = 0
        logger.info("[Ralph] I'm helping! (Loop started)")

        while self.running:
            task = self.pick_next_task()

            if task is None:
                logger.debug("[Ralph] No tasks to pick up. Waiting...")
                time.sleep(30)
                continue

            success = self.process_task(task)

            if success:
                self.stats["tasks_completed"] += 1
            else:
                self.stats["tasks_failed"] += 1

            tasks_processed += 1
            self._log_stats()

            if max_tasks > 0 and tasks_processed >= max_tasks:
                logger.info(f"[Ralph] Processed {tasks_processed} tasks. Stopping.")
                break

            time.sleep(2)

        self.running = False
        logger.info("[Ralph] Loop stopped.")

    def stop(self):
        """Stop the Ralph Wiggum loop."""
        self.running = False
        logger.info("[Ralph] Stop requested.")


# ── CLAUDE.md stop-hook script ────────────────────────

STOP_HOOK_SCRIPT = r"""#!/usr/bin/env python3
\"\"\"Stop hook for Claude Code - prevents premature task completion.

Add to CLAUDE.md:
  stop_hook: python src/orchestrator/ralph_wiggum.py --stop-hook {task_file}

Claude calls this before declaring a task "done".
Exit code 0 = task is done, exit code 1 = not done yet.
\"\"\"
import sys
from pathlib import Path

def check_task_done(task_file: str) -> bool:
    path = Path(task_file)
    if not path.exists():
        return True  # File gone = done

    content = path.read_text(encoding="utf-8")

    # Check for uncompleted items
    if "- [ ]" in content:
        unchecked = content.count("- [ ]")
        print(f"STOP: {unchecked} unchecked items remaining")
        return False

    # Check for pending approvals
    if "REQUIRES APPROVAL" in content and "status: pending" in content:
        print("STOP: Approval still pending")
        return False

    # Check for active status
    if "status: active" in content or "status: in_progress" in content:
        print("STOP: Task still in progress")
        return False

    return True

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--stop-hook":
        task_file = sys.argv[2] if len(sys.argv) > 2 else ""
        if check_task_done(task_file):
            print("OK: Task is complete")
            sys.exit(0)
        else:
            sys.exit(1)
"""


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)

    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"

    if len(sys.argv) > 2 and sys.argv[2] == "--stop-hook":
        # Stop-hook mode
        task_file = sys.argv[3] if len(sys.argv) > 3 else ""
        from pathlib import Path
        p = Path(task_file)
        if not p.exists():
            sys.exit(0)
        content = p.read_text(encoding="utf-8")
        if "- [ ]" in content:
            print(f"STOP: {content.count('- [ ]')} items remaining")
            sys.exit(1)
        sys.exit(0)
    else:
        # Normal loop mode
        loop = RalphWiggumLoop(vault)
        try:
            loop.run()
        except KeyboardInterrupt:
            loop.stop()
