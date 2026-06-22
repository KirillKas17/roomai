import os
import numpy as np
from PIL import Image

from core.logging.logger import get_logger

logger = get_logger()


class LightingCritic:
    """
    Evaluates light direction consistency, overexposure, color temperatures,
    and boundary lighting coherence near the edit mask seam.
    """

    async def evaluate(
        self,
        image_path: str,
        stats: dict[str, float],
        mask_path: str | None = None
    ) -> float:
        if not os.path.exists(image_path):
            return 1.0

        score = 0.95

        brightness = stats.get("brightness", 0.5)

        # 1. Проверка на пересвет (Overexposure)
        if brightness > 0.78:
            score -= 0.20
            logger.info(
                f"Lighting Critic: Overexposure (brightness: {brightness:.2f}), "
                f"reducing score."
            )
        elif brightness > 0.72:
            score -= 0.05

        # 2. Проверка на недосвет (Underexposure)
        if brightness < 0.28:
            score -= 0.15
            logger.info(
                f"Lighting Critic: Underexposure (brightness: {brightness:.2f}), "
                f"reducing score."
            )

        # 3. Анализ когерентности на границе шва (Mask boundary coherence)
        if mask_path and os.path.exists(mask_path):
            try:
                img = Image.open(image_path).convert("L")
                mask = Image.open(mask_path).convert("L")

                # Масштабируем до одного размера
                img = img.resize((256, 256))
                mask = mask.resize((256, 256), Image.Resampling.NEAREST)

                arr_img = np.asarray(img, dtype=np.float32) / 255.0
                arr_mask = np.asarray(mask, dtype=np.float32) / 255.0

                # Находим пиксели непосредственно внутри и снаружи маски (граница)
                # Размываем маску слегка, чтобы получить зону перехода
                from scipy.ndimage import binary_dilation
                mask_bin = arr_mask > 0.5
                dilated = binary_dilation(mask_bin, iterations=3)
                boundary_zone = dilated & ~mask_bin

                if np.any(boundary_zone) and np.any(mask_bin):
                    mean_inner = np.mean(arr_img[mask_bin])
                    mean_boundary = np.mean(arr_img[boundary_zone])
                    brightness_diff = float(np.abs(mean_inner - mean_boundary))

                    logger.info(
                        f"Lighting Critic: Seam boundary brightness diff = "
                        f"{brightness_diff:.4f}"
                    )

                    # Если разница яркостей на стыке значительна (> 0.25), снижаем оценку
                    if brightness_diff > 0.25:
                        score -= 0.20
                        logger.info(
                            f"Lighting Critic: Sharp lighting mismatch at the "
                            f"mask seam boundary (diff: {brightness_diff:.3f})."
                        )
                    elif brightness_diff > 0.15:
                        score -= 0.08
            except Exception as e:
                logger.error(f"Lighting Critic boundary analysis failed: {e}")

        # 4. Проверка сбалансированности световых градиентов
        try:
            img = Image.open(image_path).convert("L")
            img.thumbnail((128, 128))
            arr = np.asarray(img, dtype=np.float32) / 255.0

            left_half = arr[:, :64]
            right_half = arr[:, 64:]
            left_mean = np.mean(left_half)
            right_mean = np.mean(right_half)

            if abs(left_mean - right_mean) > 0.45:
                score -= 0.10
                logger.info(
                    f"Lighting Critic: Unbalanced lighting gradient "
                    f"(diff: {abs(left_mean - right_mean):.2f})."
                )
        except Exception as e:
            logger.error(f"Lighting Critic gradient analysis failed: {e}")

        # 5. Анализ смешанных цветовых температур (mixed color temperatures)
        try:
            img_rgb = Image.open(image_path).convert("RGB")
            img_rgb.thumbnail((128, 128))
            arr_rgb = np.asarray(img_rgb, dtype=np.float32) / 255.0

            left_rgb = np.mean(arr_rgb[:, :64], axis=(0, 1))
            right_rgb = np.mean(arr_rgb[:, 64:], axis=(0, 1))

            # Разница в балансе каналов (теплый R - холодный B)
            left_temp = left_rgb[0] - left_rgb[2]
            right_temp = right_rgb[0] - right_rgb[2]
            temp_diff = abs(left_temp - right_temp)

            if temp_diff > 0.35:
                score -= 0.15
                logger.info(
                    f"Lighting Critic: Mixed color temperatures detected "
                    f"(temp diff: {temp_diff:.2f})."
                )
        except Exception as e:
            logger.error(f"Lighting Critic color temp analysis failed: {e}")

        score = max(0.1, min(1.0, score))
        logger.info(f"Lighting Critic Result: score = {score:.2f}")
        return round(score, 2)
