import time
from typing import Dict, Any, List
from sqlalchemy import select, func
from core.database.session import AsyncSessionLocal
from core.database.models import WorkerDB, Task as DBTask
from core.generation.gpu_runtime_state import GPURuntimeState
from core.observability.metrics import MetricsCollector

class RuntimeTelemetry:
    def __init__(self):
        self.gpu_state = GPURuntimeState()
        self.collector = MetricsCollector.get_instance()

    async def get_system_status(self) -> Dict[str, Any]:
        """Returns a snapshot of current system health and utilization."""
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        
        # Query DB for active workers and tasks
        active_workers = 0
        pending_tasks = 0
        started_tasks = 0
        
        try:
            async with AsyncSessionLocal() as session:
                workers_res = await session.execute(
                    select(func.count(WorkerDB.id)).where(WorkerDB.status == "active")
                )
                active_workers = workers_res.scalar() or 0
                
                tasks_pending_res = await session.execute(
                    select(func.count(DBTask.id)).where(DBTask.status == "pending")
                )
                pending_tasks = tasks_pending_res.scalar() or 0
                
                tasks_started_res = await session.execute(
                    select(func.count(DBTask.id)).where(DBTask.status == "started")
                )
                started_tasks = tasks_started_res.scalar() or 0
        except Exception:
            # Fallback if DB isn't fully ready or locked
            pass

        return {
            "timestamp": now,
            "gpu": {
                "device": self.gpu_state.device_name,
                "total_vram_mb": round(self.gpu_state.total_memory_mb, 1),
                "allocated_vram_mb": round(self.gpu_state.get_allocated_vram(), 1),
                "cached_vram_mb": round(self.gpu_state.get_cached_vram(), 1),
                "free_vram_mb": round(self.gpu_state.get_free_vram(), 1)
            },
            "cluster": {
                "active_workers": active_workers,
                "pending_tasks": pending_tasks,
                "active_tasks": started_tasks
            },
            "stats": self.collector.get_stats()
        }
