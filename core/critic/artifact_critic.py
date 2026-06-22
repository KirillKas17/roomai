import os
import cv2
import numpy as np
from PIL import Image

from core.logging.logger import get_logger

logger = get_logger()


def local_ssim(img1: np.ndarray, img2: np.ndarray) -> float:
    """
    Computes local SSIM between two grayscale images using OpenCV.
    """
    C1 = (0.01 * 255) ** 2
    C2 = (0.03 * 255) ** 2

    img1 = img1.astype(np.float64)
    img2 = img2.astype(np.float64)

    kernel = np.ones((3, 3), np.float64) / 9.0

    mu1 = cv2.filter2D(img1, -1, kernel)
    mu2 = cv2.filter2D(img2, -1, kernel)

    mu1_sq = mu1**2
    mu2_sq = mu2**2
    mu1_mu2 = mu1 * mu2

    sigma1_sq = cv2.filter2D(img1**2, -1, kernel) - mu1_sq
    sigma2_sq = cv2.filter2D(img2**2, -1, kernel) - mu2_sq
    sigma12 = cv2.filter2D(img1 * img2, -1, kernel) - mu1_mu2

    num = (2 * mu1_mu2 + C1) * (2 * sigma12 + C2)
    den = (mu1_sq + mu2_sq + C1) * (sigma1_sq + sigma2_sq + C2)

    ssim_map = num / (den + 1e-8)
    return float(np.mean(ssim_map))


class ArtifactCritic:
    """
    Evaluates blurry edges, melted textures, and mask seam visibility/corruption.
    """

    async def evaluate(
        self,
        image_path: str,
        original_image_path: str | None = None,
        mask_path: str | None = None
    ) -> float:
        if not os.path.exists(image_path):
            return 1.0

        score = 0.95

        # 1. Анализ резкости через Laplacian variance (детекция размытия)
        try:
            img = Image.open(image_path).convert("L")
            img_np = np.array(img)
            laplacian_var = float(cv2.Laplacian(img_np, cv2.CV_64F).var())

            # Пороги оценки четкости
            if laplacian_var < 35.0:
                score -= 0.25
                logger.info(
                    f"Artifact Critic: Extremely blurry texture (Laplacian var: "
                    f"{laplacian_var:.2f}), reducing score."
                )
            elif laplacian_var < 80.0:
                score -= 0.10
                logger.info(
                    f"Artifact Critic: Soft/low-contrast edges (Laplacian var: "
                    f"{laplacian_var:.2f})."
                )

            # Детекция аномально резких перепадов (seam corruption) по Лапласиану
            normalized_lap = np.abs(cv2.Laplacian(img_np, cv2.CV_64F)) / 255.0
            max_lap_val = float(np.max(normalized_lap))
            if max_lap_val > 0.85:
                score -= 0.15
                logger.info(
                    f"Artifact Critic: Seam corruption detected via abnormal "
                    f"local sharpness (max laplacian: {max_lap_val:.2f}), "
                    f"reducing score."
                )
        except Exception as e:
            logger.error(f"Artifact Critic sharpness analysis failed: {e}")

        # 2. Детекция видимости швов (Seam Visibility) на основе SSIM в зоне перехода
        if original_image_path and mask_path:
            if os.path.exists(original_image_path) and os.path.exists(mask_path):
                try:
                    bg_img = Image.open(original_image_path).convert("L")
                    fg_img = Image.open(image_path).convert("L")
                    mask_img = Image.open(mask_path).convert("L")

                    w, h = bg_img.size
                    fg_img = fg_img.resize((w, h))
                    mask_img = mask_img.resize((w, h)).convert("L")

                    bg_np = np.array(bg_img)
                    fg_np = np.array(fg_img)
                    mask_arr = np.array(mask_img)

                    # Выделяем границу шва (дилатация - эрозия)
                    kernel_dilate = np.ones((11, 11), np.uint8)
                    dilated_mask = cv2.dilate(mask_arr, kernel_dilate, iterations=1)

                    kernel_erode = np.ones((11, 11), np.uint8)
                    eroded_mask = cv2.erode(mask_arr, kernel_erode, iterations=1)

                    border_zone = np.logical_and(dilated_mask > 127, eroded_mask <= 127)

                    if np.any(border_zone):
                        # Считаем локальный SSIM в зоне шва
                        border_bg = bg_np[border_zone]
                        border_fg = fg_np[border_zone]
                        ssim_val = local_ssim(border_bg, border_fg)

                        logger.info(f"Artifact Critic: Boundary Seam SSIM = {ssim_val:.4f}")

                        if ssim_val < 0.70:
                            score -= 0.20
                            logger.info(
                                f"Artifact Critic: Very visible / distorted seam "
                                f"(SSIM: {ssim_val:.3f}), reducing score."
                            )
                        elif ssim_val < 0.85:
                            score -= 0.08
                except Exception as e:
                    logger.error(f"Artifact Critic seam visibility analysis failed: {e}")

        score = max(0.1, min(1.0, score))
        logger.info(f"Artifact Critic Result: score = {score:.2f}")
        return round(score, 2)
