import time
from typing import Dict, Any, Optional
from core.observability.metrics import MetricsCollector

class MetricsRegistry:
    _instance: Optional['MetricsRegistry'] = None

    def __init__(self):
        self.collector = MetricsCollector.get_instance()
        self.inference_latencies: dict[str, list[float]] = {}
        self.gpu_residency_times: dict[str, float] = {}
        self.rerolls = 0
        self.stale_rejections = 0
        self.stale_checks = 0
        self.coalesced_previews = 0
        self.cache_hits = 0
        self.cache_misses = 0
        self.checkpoint_recoveries = 0

    @classmethod
    def get_instance(cls) -> 'MetricsRegistry':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def record_inference_latency(self, provider: str, duration: float) -> None:
        self.inference_latencies.setdefault(provider, []).append(duration)
        self.collector._write_telemetry("inference_metrics", {
            "provider": provider,
            "latency_seconds": round(duration, 3)
        })

    def record_queue_wait_time(self, wait_time: float) -> None:
        self.collector._write_telemetry("queue_wait_metrics", {
            "wait_time_seconds": round(wait_time, 3)
        })

    def record_vram_fragmentation(self, score: float) -> None:
        self.collector._write_telemetry("vram_fragmentation_metrics", {
            "fragmentation_ratio": round(score, 3)
        })

    def record_reroll_count(self, count: int = 1) -> None:
        self.rerolls += count
        self.collector._write_telemetry("reroll_metrics", {
            "reroll_count": self.rerolls
        })

    def record_stale_rejection_rate(self, is_rejected: bool) -> None:
        self.stale_checks += 1
        if is_rejected:
            self.stale_rejections += 1
        rate = self.stale_rejections / self.stale_checks if self.stale_checks > 0 else 0.0
        self.collector._write_telemetry("stale_rejection_metrics", {
            "rejections": self.stale_rejections,
            "total_checks": self.stale_checks,
            "rejection_rate": round(rate, 3)
        })

    def record_preview_coalescing_efficiency(self, count: int = 1) -> None:
        self.coalesced_previews += count
        self.collector._write_telemetry("coalesced_metrics", {
            "coalesced_previews_count": self.coalesced_previews
        })

    def record_cache_hit_ratio(self, hit: bool) -> None:
        if hit:
            self.cache_hits += 1
        else:
            self.cache_misses += 1
        total = self.cache_hits + self.cache_misses
        ratio = self.cache_hits / total if total > 0 else 0.0
        self.collector._write_telemetry("cache_metrics", {
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "hit_ratio": round(ratio, 3)
        })

    def record_gpu_residency_time(self, provider: str, duration: float) -> None:
        self.gpu_residency_times[provider] = self.gpu_residency_times.get(provider, 0.0) + duration
        self.collector._write_telemetry("gpu_residency_metrics", {
            "provider": provider,
            "residency_seconds": round(duration, 3)
        })

    def record_checkpoint_recovery(self, task_id: str) -> None:
        self.checkpoint_recoveries += 1
        self.collector._write_telemetry("checkpoint_recovery_metrics", {
            "task_id": task_id,
            "total_recoveries": self.checkpoint_recoveries
        })
