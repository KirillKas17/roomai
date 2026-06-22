import time
from typing import Optional
from core.logging.logger import get_logger

logger = get_logger()

class CircuitBreaker:
    """
    Unified Circuit Breaker for resilience.
    Protects both external ML APIs and database connections from cascading failures.
    Transitions through CLOSED, OPEN, and HALF-OPEN states.
    """
    def __init__(self, name: str = "default", failure_threshold: int = 3, recovery_timeout: float = 30.0, **kwargs):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = kwargs.get("recovery_timeout_sec", recovery_timeout)
        self.failure_count = 0
        self.state = "CLOSED"  # CLOSED, OPEN, HALF-OPEN
        self.last_state_change = time.time()

    def record_success(self) -> None:
        self.failure_count = 0
        if self.state != "CLOSED":
            logger.info(f"[CircuitBreaker-{self.name}] State changed to CLOSED (recovered)")
            self.state = "CLOSED"
        self.last_state_change = time.time()

    def record_failure(self) -> None:
        self.failure_count += 1
        logger.warning(f"[CircuitBreaker-{self.name}] Failure recorded. Count: {self.failure_count}/{self.failure_threshold}")
        if self.failure_count >= self.failure_threshold and self.state != "OPEN":
            logger.error(f"[CircuitBreaker-{self.name}] Threshold exceeded! State changed to OPEN")
            self.state = "OPEN"
            self.last_state_change = time.time()

    def allow_request(self) -> bool:
        if self.state == "CLOSED":
            return True
        if self.state == "OPEN":
            # Check if recovery timeout has expired to transition to HALF-OPEN
            if time.time() - self.last_state_change > self.recovery_timeout:
                logger.info(f"[CircuitBreaker-{self.name}] Recovery timeout expired. State changed to HALF-OPEN")
                self.state = "HALF-OPEN"
                self.last_state_change = time.time()
                return True
            return False
        return True
