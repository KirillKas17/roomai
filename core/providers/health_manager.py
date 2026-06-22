import time
from typing import Optional
from core.logging.logger import get_logger

logger = get_logger()


class ProviderHealthManager:
    """
    Manages the health status, cooldown, and failure budgets of AI generation/LLM providers.
    Implements a Circuit Breaker pattern to avoid cascade failures and CPU/GPU spikes.
    """
    _instance: Optional['ProviderHealthManager'] = None

    def __init__(self, failure_threshold: int = 3, cooldown_duration_sec: float = 60.0):
        self.failure_threshold = failure_threshold
        self.cooldown_duration = cooldown_duration_sec
        self._failures: dict[str, int] = {}
        self._last_failure_time: dict[str, float] = {}

    @classmethod
    def get_instance(cls) -> 'ProviderHealthManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def is_healthy(self, provider_name: str) -> bool:
        """
        Checks if a provider is currently healthy and not in cooldown.
        """
        failures = self._failures.get(provider_name, 0)
        if failures < self.failure_threshold:
            return True

        last_fail = self._last_failure_time.get(provider_name, 0.0)
        elapsed = time.time() - last_fail
        if elapsed > self.cooldown_duration:
            # Cooldown elapsed, reset failures to allow a trial request
            logger.info(f"[HealthManager] Cooldown for provider '{provider_name}' expired. Resetting health trial.")
            self.record_success(provider_name)
            return True

        return False

    def record_failure(self, provider_name: str, error_msg: str | None = None):
        """
        Records a failure for the provider and updates circuit breaker state.
        """
        now = time.time()
        self._failures[provider_name] = self._failures.get(provider_name, 0) + 1
        self._last_failure_time[provider_name] = now
        
        failures = self._failures[provider_name]
        logger.warning(
            f"[HealthManager] Recorded failure for '{provider_name}' (count: {failures}/{self.failure_threshold}). "
            f"Error: {error_msg}"
        )
        
        if failures >= self.failure_threshold:
            logger.error(
                f"[HealthManager] CIRCUIT BREAKER TRIGGERED for provider '{provider_name}'. "
                f"Tripping to COOLDOWN state for {self.cooldown_duration}s."
            )

    def record_success(self, provider_name: str):
        """
        Resets the failure budget when a provider succeeds.
        """
        if self._failures.get(provider_name, 0) > 0:
            logger.info(f"[HealthManager] Provider '{provider_name}' returned successful response. Resetting failures.")
        self._failures[provider_name] = 0
        self._last_failure_time[provider_name] = 0.0

    def get_cooldown_remaining(self, provider_name: str) -> float:
        """
        Returns remaining cooldown duration in seconds.
        """
        if self.is_healthy(provider_name):
            return 0.0
        last_fail = self._last_failure_time.get(provider_name, 0.0)
        elapsed = time.time() - last_fail
        return max(0.0, self.cooldown_duration - elapsed)
