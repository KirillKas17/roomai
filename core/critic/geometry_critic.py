import os
import numpy as np
from PIL import Image

from core.logging.logger import get_logger
from core.config.loader import get_config
from core.providers.registry import ProviderRegistry, ProviderType

logger = get_logger()


class GeometryCritic:
    """
    Evaluates wall straightness, perspective distortion, and geometry drift
    by comparing source and generated depth maps.
    """

    async def evaluate(self, image_path: str, depth_map_path: str | None = None) -> float:
        """
        Returns geometry score from 0.0 (warped) to 1.0 (perfectly stable).
        """
        if not os.path.exists(image_path):
            return 1.0

        score = 0.95
        is_mock = get_config().get("app.mock_mode", False)

        # 1. Анализируем градиенты исходной карты глубин
        if depth_map_path and os.path.exists(depth_map_path):
            try:
                img = Image.open(depth_map_path).convert("L")
                img.thumbnail((256, 256))
                arr = np.asarray(img, dtype=np.float32) / 255.0

                # Считаем производные (градиенты) по X
                dx = np.diff(arr, axis=1)
                std_dx = float(np.std(dx))

                if std_dx > 0.08:
                    score -= 0.20
                    logger.info(
                        f"Geometry Critic: Large depth variation "
                        f"(std_dx: {std_dx:.4f}), reducing score."
                    )
                elif std_dx > 0.05:
                    score -= 0.08
            except Exception as e:
                logger.error(f"Geometry Critic depth map analysis failed: {e}")

        # 2. Анализируем исходное изображение на волнообразное искривление потолка
        try:
            img = Image.open(image_path).convert("L")
            img.thumbnail((256, 256))
            arr = np.asarray(img, dtype=np.float32) / 255.0

            upper_roi = arr[: int(arr.shape[0] * 0.25), :]
            dy = np.diff(upper_roi, axis=0)
            std_dy = float(np.std(dy))

            if std_dy > 0.12:
                score -= 0.10
                logger.info(f"Geometry Critic: Ceiling line warping (std_dy: {std_dy:.4f}).")
        except Exception as e:
            logger.error(f"Geometry Critic image analysis failed: {e}")

        # 3. Geometry Drift Detection (сравнение исходной и сгенерированной глубин)
        if depth_map_path and os.path.exists(depth_map_path) and not is_mock:
            try:
                # Получаем vision provider для оценки глубины
                registry = ProviderRegistry.get_instance()
                vision_provider = registry.get(ProviderType.VISION)
                if vision_provider and hasattr(vision_provider, "estimate_depth"):
                    # Генерируем новую карту глубин для сгенерированного изображения
                    new_depth_path = await vision_provider.estimate_depth(image_path)
                    if new_depth_path and os.path.exists(new_depth_path):
                        # Сравниваем две карты
                        img_orig = Image.open(depth_map_path).convert("L").resize((128, 128))
                        img_new = Image.open(new_depth_path).convert("L").resize((128, 128))

                        arr_orig = np.asarray(img_orig, dtype=np.float32) / 255.0
                        arr_new = np.asarray(img_new, dtype=np.float32) / 255.0

                        # L1 дистанция между картами глубин
                        l1_diff = float(np.mean(np.abs(arr_orig - arr_new)))
                        logger.info(f"Geometry Critic: Geometry drift L1 diff = {l1_diff:.4f}")

                        # Если сдвиг большой, снижаем оценку
                        if l1_diff > 0.25:
                            score -= 0.25
                            logger.info(
                                f"Geometry Critic: Serious geometry drift detected "
                                f"(diff: {l1_diff:.3f})"
                            )
                        elif l1_diff > 0.15:
                            score -= 0.10
            except Exception as e:
                logger.error(f"Geometry Critic drift detection failed: {e}")

        score = max(0.1, min(1.0, score))
        logger.info(f"Geometry Critic Result: score = {score:.2f}")
        return round(score, 2)
