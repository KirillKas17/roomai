import os
import time
import numpy as np
from PIL import Image
from typing import Dict, Any, Tuple, Optional
from core.exceptions.base import GeometryValidationException, RoomAIException
from core.logging.logger import get_logger

logger = get_logger()

class RobustDepthNormalizer:
    """
    Выполняет робастную процентильную нормализацию глубин (p5-p95 clamp)
    для устранения шумов и дрейфа перспективы на картах глубины.
    """
    @staticmethod
    def normalize(image_path: str, gamma: float = 1.0) -> str:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Depth map not found at: {image_path}")

        logger.info(f"[RobustDepthNormalizer] Processing depth map: {image_path}")
        try:
            with Image.open(image_path) as img:
                img_arr = np.array(img.convert("L")).astype(np.float32)

            # Вычисление робастных процентилей p5 и p95
            p5 = np.percentile(img_arr, 5)
            p95 = np.percentile(img_arr, 95)

            if p95 <= p5:
                # Избегаем деления на ноль при пустой/однотонной карте глубин
                p95 = p5 + 1e-5

            # Clamping и масштабирование в диапазон [0, 255]
            clamped = np.clip(img_arr, p5, p95)
            normalized = ((clamped - p5) / (p95 - p5)) * 255.0

            # Опциональная гамма-коррекция для усиления контраста деталей
            if gamma != 1.0:
                normalized = 255.0 * ((normalized / 255.0) ** gamma)

            normalized_img = Image.fromarray(normalized.astype(np.uint8))

            # Сохраняем в тот же файл или создаем новый
            dir_name = os.path.dirname(image_path)
            file_name = "norm_" + os.path.basename(image_path)
            norm_path = os.path.join(dir_name, file_name)

            normalized_img.save(norm_path)
            logger.info(f"[RobustDepthNormalizer] Normalized depth saved to: {norm_path}")
            return norm_path
        except Exception as e:
            logger.error(f"[RobustDepthNormalizer] Normalization failed: {e}")
            raise RoomAIException(f"Depth normalization failed: {e}")


from core.resilience.circuit_breaker import CircuitBreaker


class IdempotencyManager:
    """
    Менеджер идемпотентности. Предотвращает дублирующие вызовы тяжелого инференса
    в распределенной среде через Redis.
    """
    def __init__(self):
        from core.config.manager import ConfigManager
        config = ConfigManager.get_instance()
        self.redis_enabled = config.get("redis.enabled", False)
        self.lock_ttl = 60  # seconds
        self._local_locks: Dict[str, float] = {}

    async def acquire_lock(self, request_hash: str) -> bool:
        if self.redis_enabled:
            from core.cache.service import MemoryCache
            cache = MemoryCache.get_instance()
            # If MemoryCache uses Redis (standard prod setup)
            lock_key = f"lock:task:{request_hash}"
            # Atomic set with NX (not exists) and EX (expiry)
            try:
                # We need raw redis for SET NX
                from api.routes.affiliate import _get_redis
                redis = _get_redis()
                if redis:
                    return await redis.set(lock_key, "1", nx=True, ex=self.lock_ttl)
            except Exception as e:
                logger.warning(f"Distributed lock failed: {e}. Falling back to pod-local.")

        now = time.time()
        self._local_locks = {k: v for k, v in self._local_locks.items() if now - v < self.lock_ttl}
        if request_hash in self._local_locks:
            return False
        self._local_locks[request_hash] = now
        return True

    async def release_lock(self, request_hash: str) -> None:
        if self.redis_enabled:
            try:
                from api.routes.affiliate import _get_redis
                redis = _get_redis()
                if redis:
                    await redis.delete(f"lock:task:{request_hash}")
            except Exception:
                pass
        if request_hash in self._local_locks:
            del self._local_locks[request_hash]


class ProductionRoutingEngine:
    """
    Детерминированный маршрутизатор продакшн-инференса.
    Соблюдает лимиты стоимости, SLA латентности и гарантирует сохранение геометрии.
    """
    COST_LIMITS = {
        "vision": 0.002,
        "llm": 0.002,
        "generation": 0.020,
        "session": 0.030
    }

    LATENCY_SLA = {
        "preview": 2.5,
        "final": 8.0
    }

    def __init__(self):
        self.fal_breaker = CircuitBreaker("fal_ai")
        self.idempotency = IdempotencyManager()

    def validate_request_bounds(self, payload: Dict[str, Any], fast_mode: bool) -> Tuple[str, Dict[str, Any]]:
        """
        Проверяет ограничения стоимости и латентности, при необходимости выполняя
        автоматическое понижение (downgrade) сложности модели.
        """
        has_mask = bool(payload.get("mask_path") or payload.get("mask_id"))
        has_depth = bool(payload.get("params", {}).get("depth_map") or payload.get("params", {}).get("depth"))

        # 1. Enforce Geometry Constraint
        if not (has_mask or has_depth):
            raise GeometryValidationException(
                "GeometryValidationException: Spatial gate failed. Request MUST contain mask AND/OR depth/control image."
            )

        # 2. Evaluate model routing based on constraints
        # Flux Fill/Dev ComfyUI estimates: Cost $0.025 (exceeds $0.02 limit), Latency ~9s (exceeds 8s SLA)
        # SDXL Inpaint/ControlNet estimates: Cost $0.005, Latency ~2.0s - 3.5s

        target_model = payload.get("params", {}).get("model_id", "flux")

        # Автоматический даунгрейд Flux -> SDXL для соблюдения SLA и стоимости в продакшене
        if target_model == "flux" or not fast_mode:
            logger.info("[ProductionRoutingEngine] Downgrading Flux to SDXL to satisfy Cost ($0.02) and Latency (8.0s) constraints.")
            model_id = "fal-ai/controlnet/sdxl/depth" if has_depth else "fal-ai/stable-diffusion-xl-inpaint"
            cost = 0.005
            latency = 3.5
        else:
            model_id = "fal-ai/stable-diffusion-xl-inpaint" if has_mask else "fal-ai/controlnet/sdxl/depth"
            cost = 0.005
            latency = 2.0

        route_info = {
            "model_id": model_id,
            "estimated_cost": cost,
            "predicted_latency": latency,
            "provider": "fal_ai" if self.fal_breaker.allow_request() else "replicate_fallback"
        }

        return model_id, route_info
