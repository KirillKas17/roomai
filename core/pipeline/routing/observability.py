import time
from typing import Dict, Any, List
from core.logging.logger import get_logger

logger = get_logger()

class LiveTelemetryTracker:
    """
    Observability Layer for RoomAI Production.
    Tracks live per-step metrics, latency breakdown per provider, and total session cost.
    """
    _instance = None

    def __init__(self):
        self.step_metrics: List[Dict[str, Any]] = []

    @classmethod
    def get_instance(cls) -> "LiveTelemetryTracker":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def track_step(
        self,
        task_id: str,
        step_name: str,
        provider_name: str,
        latency: float,
        cost: float,
        status: str = "success"
    ) -> None:
        metric = {
            "task_id": task_id,
            "step_name": step_name,
            "provider_name": provider_name,
            "latency_seconds": latency,
            "cost_usd": cost,
            "status": status,
            "timestamp": time.time()
        }
        self.step_metrics.append(metric)
        
        # Structured logs for OpenTelemetry / Datadog extraction
        logger.info(
            f"[Observability] STEP_METRIC | Task: {task_id} | Step: {step_name} | "
            f"Provider: {provider_name} | Latency: {latency:.4f}s | Cost: ${cost:.6f} | Status: {status}"
        )

    def get_task_summary(self, task_id: str) -> Dict[str, Any]:
        task_steps = [m for m in self.step_metrics if m["task_id"] == task_id]
        if not task_steps:
            return {"total_cost": 0.0, "total_latency": 0.0, "steps": []}
            
        total_cost = sum(m["cost_usd"] for m in task_steps)
        total_latency = sum(m["latency_seconds"] for m in task_steps)
        
        return {
            "task_id": task_id,
            "total_cost": total_cost,
            "total_latency": total_latency,
            "steps": task_steps
        }
