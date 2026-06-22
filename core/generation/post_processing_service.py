import os
import cv2
import numpy as np
from core.logging.logger import get_logger

logger = get_logger()

class VisualDriftDetector:
    """Evaluates visual divergence between preview/intermediate and final renders."""

    @staticmethod
    def calculate_drift(preview_path: str, final_path: str) -> dict[str, float]:
        if not preview_path or not final_path:
            return {"l1_drift": 0.0, "ssim_drift": 0.0}
        if not os.path.exists(preview_path) or not os.path.exists(final_path):
            return {"l1_drift": 0.0, "ssim_drift": 0.0}

        try:
            img_prev = cv2.imread(preview_path)
            img_final = cv2.imread(final_path)

            if img_prev is None or img_final is None:
                return {"l1_drift": 0.0, "ssim_drift": 0.0}

            target_size = (384, 384)
            img_prev_res = cv2.resize(
                img_prev, target_size, interpolation=cv2.INTER_AREA
            )
            img_final_res = cv2.resize(
                img_final, target_size, interpolation=cv2.INTER_AREA
            )

            l1_diff = np.mean(
                np.abs(img_prev_res.astype(np.float64) - img_final_res.astype(np.float64))
            )
            l1_drift = float(l1_diff / 255.0)

            gray_prev = cv2.cvtColor(img_prev_res, cv2.COLOR_BGR2GRAY)
            gray_final = cv2.cvtColor(img_final_res, cv2.COLOR_BGR2GRAY)

            from core.critic.artifact_critic import local_ssim
            ssim_val = local_ssim(gray_prev, gray_final)
            ssim_drift = float(1.0 - ssim_val)

            return {"l1_drift": l1_drift, "ssim_drift": ssim_drift}
        except Exception as e:
            logger.error(f"Error calculating visual drift: {e}")
            return {"l1_drift": 0.0, "ssim_drift": 0.0}

class PostProcessingService:
    """Coordinates post-processing evaluation, including drift metrics."""
    
    def __init__(self):
        self.detector = VisualDriftDetector()

    def evaluate_drift(self, preview_path: str, final_path: str) -> dict[str, float]:
        return self.detector.calculate_drift(preview_path, final_path)
