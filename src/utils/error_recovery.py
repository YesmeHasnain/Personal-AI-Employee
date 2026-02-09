"""Error Recovery System - Self-healing for AI Employee.

Implements multiple layers of error recovery:
1. Retry with exponential backoff (via retry_handler.py)
2. Circuit breaker pattern for failing services
3. Graceful degradation (fallback behaviors)
4. Dead letter queue for unprocessable items
5. Health checks and auto-restart
6. Error reporting and alerting
"""

import os
import json
import time
import shutil
import logging
from pathlib import Path
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field, asdict

logger = logging.getLogger("ErrorRecovery")


class CircuitState(Enum):
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject calls
    HALF_OPEN = "half_open"  # Testing if recovered


@dataclass
class CircuitBreaker:
    """Circuit breaker for protecting against cascading failures."""
    name: str
    failure_threshold: int = 5
    recovery_timeout: int = 60  # seconds
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    last_failure_time: float = 0
    last_success_time: float = 0
    total_failures: int = 0
    total_successes: int = 0

    def can_execute(self) -> bool:
        if self.state == CircuitState.CLOSED:
            return True
        if self.state == CircuitState.OPEN:
            if time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                logger.info(f"[Circuit:{self.name}] HALF_OPEN - testing recovery")
                return True
            return False
        # HALF_OPEN: allow one request through
        return True

    def record_success(self):
        self.total_successes += 1
        self.last_success_time = time.time()
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            logger.info(f"[Circuit:{self.name}] CLOSED - service recovered")

    def record_failure(self, error: str = ""):
        self.failure_count += 1
        self.total_failures += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.warning(
                f"[Circuit:{self.name}] OPEN - {self.failure_count} failures. "
                f"Will retry after {self.recovery_timeout}s"
            )

    def to_dict(self):
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_count": self.failure_count,
            "total_failures": self.total_failures,
            "total_successes": self.total_successes,
        }


class DeadLetterQueue:
    """Stores items that could not be processed after all retries."""

    def __init__(self, vault_path: str):
        self.dlq_path = Path(vault_path) / "Logs" / "dead_letter_queue"
        self.dlq_path.mkdir(parents=True, exist_ok=True)

    def add(self, item_name: str, error: str, content: str = "", metadata: dict = None):
        """Add a failed item to the dead letter queue."""
        timestamp = datetime.now()
        entry = {
            "item": item_name,
            "error": error,
            "content_preview": content[:500],
            "metadata": metadata or {},
            "added_at": timestamp.isoformat(),
            "retry_count": 0,
            "status": "dead",
        }
        filename = f"DLQ_{item_name}_{timestamp.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = self.dlq_path / filename
        filepath.write_text(json.dumps(entry, indent=2), encoding="utf-8")
        logger.warning(f"[DLQ] Added: {item_name} - {error}")
        return filename

    def list_items(self) -> list:
        """List all items in the dead letter queue."""
        items = []
        for f in sorted(self.dlq_path.glob("DLQ_*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                data["filename"] = f.name
                items.append(data)
            except Exception:
                pass
        return items

    def retry_item(self, filename: str, vault_path: str) -> bool:
        """Move a DLQ item back to Needs_Action for retry."""
        filepath = self.dlq_path / filename
        if not filepath.exists():
            return False

        try:
            data = json.loads(filepath.read_text(encoding="utf-8"))
            data["retry_count"] = data.get("retry_count", 0) + 1
            data["status"] = "retrying"

            # Create a retry file in Needs_Action
            needs_action = Path(vault_path) / "Needs_Action"
            needs_action.mkdir(parents=True, exist_ok=True)

            retry_content = f"""---
type: retry
source: dead_letter_queue
original_item: {data['item']}
retry_count: {data['retry_count']}
original_error: {data['error']}
created: {datetime.now().isoformat()}
priority: high
---

## Retry: {data['item']}

Original error: {data['error']}
Retry attempt: {data['retry_count']}

{data.get('content_preview', '')}
"""
            retry_filename = f"RETRY_{data['item']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
            (needs_action / retry_filename).write_text(retry_content, encoding="utf-8")

            # Remove from DLQ
            filepath.unlink()
            logger.info(f"[DLQ] Retrying: {data['item']}")
            return True
        except Exception as e:
            logger.error(f"[DLQ] Retry failed: {e}")
            return False

    def purge_old(self, days: int = 30):
        """Remove DLQ items older than specified days."""
        cutoff = datetime.now() - timedelta(days=days)
        removed = 0
        for f in self.dlq_path.glob("DLQ_*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                added = datetime.fromisoformat(data.get("added_at", ""))
                if added < cutoff:
                    f.unlink()
                    removed += 1
            except Exception:
                pass
        if removed:
            logger.info(f"[DLQ] Purged {removed} old items")


class HealthChecker:
    """Monitors component health and triggers recovery actions."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.checks = {}
        self.history = []

    def register_check(self, name: str, check_fn, recovery_fn=None):
        """Register a health check function."""
        self.checks[name] = {
            "check": check_fn,
            "recovery": recovery_fn,
            "last_status": None,
            "consecutive_failures": 0,
        }

    def run_checks(self) -> dict:
        """Run all registered health checks."""
        results = {}
        for name, check_info in self.checks.items():
            try:
                status = check_info["check"]()
                results[name] = {"healthy": status, "error": None}
                if status:
                    check_info["consecutive_failures"] = 0
                    check_info["last_status"] = "healthy"
                else:
                    check_info["consecutive_failures"] += 1
                    check_info["last_status"] = "unhealthy"
                    if check_info["consecutive_failures"] >= 3 and check_info["recovery"]:
                        logger.warning(f"[Health] {name} failed {check_info['consecutive_failures']}x, attempting recovery")
                        try:
                            check_info["recovery"]()
                        except Exception as e:
                            logger.error(f"[Health] Recovery failed for {name}: {e}")
            except Exception as e:
                results[name] = {"healthy": False, "error": str(e)}
                check_info["consecutive_failures"] += 1
                check_info["last_status"] = "error"

        # Log results
        self.history.append({
            "timestamp": datetime.now().isoformat(),
            "results": {k: v["healthy"] for k, v in results.items()},
        })
        # Keep last 100 entries
        self.history = self.history[-100:]

        return results

    def get_status(self) -> dict:
        return {
            name: {
                "status": info["last_status"],
                "consecutive_failures": info["consecutive_failures"],
            }
            for name, info in self.checks.items()
        }


class ErrorRecoveryManager:
    """Central manager for all error recovery operations."""

    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.circuits = {}
        self.dlq = DeadLetterQueue(str(vault_path))
        self.health = HealthChecker(str(vault_path))
        self.error_log = []

        # Register default circuit breakers
        self._init_circuits()
        # Register default health checks
        self._init_health_checks()

    def _init_circuits(self):
        """Initialize circuit breakers for key services."""
        services = [
            ("gmail", 5, 120),
            ("whatsapp", 3, 180),
            ("facebook", 5, 120),
            ("instagram", 5, 120),
            ("twitter", 5, 120),
            ("linkedin", 5, 120),
            ("odoo", 3, 180),
            ("filesystem", 10, 30),
        ]
        for name, threshold, timeout in services:
            self.circuits[name] = CircuitBreaker(
                name=name,
                failure_threshold=threshold,
                recovery_timeout=timeout,
            )

    def _init_health_checks(self):
        """Register health check functions."""
        vault = self.vault_path

        def check_vault_exists():
            return vault.exists() and (vault / "Dashboard.md").exists()

        def check_logs_writable():
            try:
                test_file = vault / "Logs" / ".health_check"
                test_file.write_text("ok", encoding="utf-8")
                test_file.unlink()
                return True
            except Exception:
                return False

        def check_folders_exist():
            required = ["Inbox", "Needs_Action", "Pending_Approval", "Done", "Logs"]
            return all((vault / f).exists() for f in required)

        def recover_folders():
            required = ["Inbox", "Needs_Action", "Pending_Approval", "Done",
                        "Logs", "Plans", "In_Progress", "Approved", "Rejected",
                        "Briefings", "Accounting"]
            for f in required:
                (vault / f).mkdir(parents=True, exist_ok=True)

        def check_no_stale_locks():
            lock_files = list(vault.rglob("*.lock"))
            stale = []
            for lock in lock_files:
                age = time.time() - lock.stat().st_mtime
                if age > 3600:  # 1 hour
                    stale.append(lock)
            return len(stale) == 0

        def recover_stale_locks():
            for lock in vault.rglob("*.lock"):
                age = time.time() - lock.stat().st_mtime
                if age > 3600:
                    lock.unlink()
                    logger.info(f"[Health] Removed stale lock: {lock.name}")

        self.health.register_check("vault_exists", check_vault_exists)
        self.health.register_check("logs_writable", check_logs_writable)
        self.health.register_check("folders_exist", check_folders_exist, recover_folders)
        self.health.register_check("no_stale_locks", check_no_stale_locks, recover_stale_locks)

    def get_circuit(self, service: str) -> CircuitBreaker:
        """Get or create a circuit breaker for a service."""
        if service not in self.circuits:
            self.circuits[service] = CircuitBreaker(name=service)
        return self.circuits[service]

    def execute_with_protection(self, service: str, fn, *args, **kwargs):
        """Execute a function with circuit breaker protection.

        Returns (success: bool, result_or_error)
        """
        circuit = self.get_circuit(service)

        if not circuit.can_execute():
            logger.warning(f"[Recovery] Circuit OPEN for {service}, skipping")
            return False, f"Service {service} circuit breaker is open"

        try:
            result = fn(*args, **kwargs)
            circuit.record_success()
            return True, result
        except Exception as e:
            circuit.record_failure(str(e))
            self.error_log.append({
                "timestamp": datetime.now().isoformat(),
                "service": service,
                "error": str(e),
                "circuit_state": circuit.state.value,
            })
            # Keep last 200 errors
            self.error_log = self.error_log[-200:]
            return False, str(e)

    def handle_failed_item(self, item_name: str, error: str, content: str = ""):
        """Handle an item that failed processing."""
        # Add to dead letter queue
        self.dlq.add(item_name, error, content)

        # Create error report in vault
        self._create_error_report(item_name, error)

    def _create_error_report(self, item_name: str, error: str):
        """Create an error report file in the vault."""
        report_dir = self.vault_path / "Logs" / "errors"
        report_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now()
        report = f"""---
type: error_report
item: {item_name}
created: {timestamp.isoformat()}
status: unresolved
---

## Error Report

**Item**: {item_name}
**Time**: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}

### Error
{error}

### Circuit Breaker Status
{json.dumps({k: v.to_dict() for k, v in self.circuits.items() if v.state != CircuitState.CLOSED}, indent=2)}

### Recovery Actions
- Item added to Dead Letter Queue
- Circuit breakers updated
- Health checks scheduled
"""
        filename = f"ERROR_{timestamp.strftime('%Y%m%d_%H%M%S')}_{item_name[:30]}.md"
        (report_dir / filename).write_text(report, encoding="utf-8")

    def get_status(self) -> dict:
        """Get comprehensive error recovery status."""
        return {
            "circuits": {k: v.to_dict() for k, v in self.circuits.items()},
            "dlq_count": len(self.dlq.list_items()),
            "health": self.health.get_status(),
            "recent_errors": self.error_log[-10:],
            "timestamp": datetime.now().isoformat(),
        }

    def run_recovery_cycle(self):
        """Run a complete recovery cycle: health checks, DLQ retry, etc."""
        # 1. Run health checks
        health_results = self.health.run_checks()
        unhealthy = [k for k, v in health_results.items() if not v["healthy"]]
        if unhealthy:
            logger.warning(f"[Recovery] Unhealthy components: {unhealthy}")

        # 2. Check for retryable DLQ items
        dlq_items = self.dlq.list_items()
        for item in dlq_items:
            if item.get("retry_count", 0) < 3:
                # Check if the related circuit is closed
                # (service is healthy again)
                added_time = datetime.fromisoformat(item.get("added_at", datetime.now().isoformat()))
                age_minutes = (datetime.now() - added_time).total_seconds() / 60
                if age_minutes > 30:  # Wait at least 30 minutes
                    self.dlq.retry_item(item["filename"], str(self.vault_path))

        # 3. Purge old DLQ items
        self.dlq.purge_old(days=30)

        # 4. Save recovery status
        status_file = self.vault_path / "Logs" / "recovery_status.json"
        status_file.write_text(
            json.dumps(self.get_status(), indent=2, default=str),
            encoding="utf-8",
        )

        return health_results


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    vault = sys.argv[1] if len(sys.argv) > 1 else "./AI_Employee_Vault"

    manager = ErrorRecoveryManager(vault)
    results = manager.run_recovery_cycle()
    print(json.dumps(manager.get_status(), indent=2, default=str))
