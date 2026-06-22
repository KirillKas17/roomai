import json
import os
import time
from typing import Any, Optional

from core.logging.logger import get_logger

logger = get_logger()


class MetricsCollector:
    _instance: Optional["MetricsCollector"] = None

    def __init__(self):
        self.pipeline_times: list[float] = []
        self.provider_calls: dict[str, int] = {}
        self.errors_count: dict[str, int] = {}
        self.api_latencies: list[dict[str, Any]] = []
        self.queue_sizes: list[int] = []
        
        os.makedirs("logs", exist_ok=True)
        self.telemetry_log_path = "logs/telemetry.log"

    @classmethod
    def get_instance(cls) -> "MetricsCollector":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _write_telemetry(self, event_type: str, data: dict[str, Any]):
        """Helper to write structured JSON log to telemetry.log."""
        record = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "event_type": event_type,
            **data
        }
        try:
            with open(self.telemetry_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception as e:
            logger.error(f"Failed to write telemetry log: {e}")

    def record_pipeline_time(self, duration: float):
        self.pipeline_times.append(duration)
        self._write_telemetry("pipeline_execution", {"duration_seconds": round(duration, 3)})

    def record_provider_call(self, provider_name: str):
        self.provider_calls[provider_name] = self.provider_calls.get(provider_name, 0) + 1
        self._write_telemetry("provider_call", {"provider_name": provider_name})

    def record_error(self, error_type: str):
        self.errors_count[error_type] = self.errors_count.get(error_type, 0) + 1
        self._write_telemetry("error", {"error_type": error_type})

    def record_api_latency(self, path: str, method: str, duration: float, status_code: int):
        latency_record = {
            "path": path,
            "method": method,
            "duration_seconds": round(duration, 4),
            "status_code": status_code
        }
        self.api_latencies.append(latency_record)
        self._write_telemetry("api_request", latency_record)

    def record_queue_size(self, size: int):
        self.queue_sizes.append(size)
        self._write_telemetry("queue_metrics", {"queue_size": size})

    def record_gpu_metrics(self, stage: str, trace_id: str = "N/A"):
        import torch
        if torch.cuda.is_available():
            try:
                allocated = torch.cuda.memory_allocated() / (1024 * 1024)
                reserved = torch.cuda.memory_reserved() / (1024 * 1024)
                gpu_name = torch.cuda.get_device_name(0)
                gpu_data = {
                    "stage": stage,
                    "trace_id": trace_id,
                    "allocated_mb": round(allocated, 2),
                    "reserved_mb": round(reserved, 2),
                    "gpu_device": gpu_name
                }
                self._write_telemetry("gpu_metrics", gpu_data)
            except Exception as e:
                logger.error(f"Failed to fetch GPU VRAM metrics: {e}")

    def get_stats(self) -> dict[str, Any]:
        avg_api = 0.0
        if self.api_latencies:
            avg_api = sum(item["duration_seconds"] for item in self.api_latencies) / len(self.api_latencies)
            
        return {
            "avg_pipeline_time": sum(self.pipeline_times) / len(self.pipeline_times) if self.pipeline_times else 0,
            "provider_stats": self.provider_calls,
            "error_stats": self.errors_count,
            "avg_api_latency": round(avg_api, 4),
            "total_requests": len(self.api_latencies),
            "avg_queue_size": sum(self.queue_sizes) / len(self.queue_sizes) if self.queue_sizes else 0
        }
