import os
import io
import cv2
import numpy as np
from PIL import Image

def calculate_ssim(img1: np.ndarray, img2: np.ndarray) -> float:
    """
    Computes structural similarity index (SSIM) between two grayscale images.
    """
    C1 = (0.01 * 255) ** 2
    C2 = (0.03 * 255) ** 2
    
    img1 = img1.astype(np.float64)
    img2 = img2.astype(np.float64)
    
    kernel = np.ones((3, 3), np.float64) / 9.0
    
    mu1 = cv2.filter2D(img1, -1, kernel)
    mu2 = cv2.filter2D(img2, -1, kernel)
    
    mu1_sq = mu1 ** 2
    mu2_sq = mu2 ** 2
    mu1_mu2 = mu1 * mu2
    
    sigma1_sq = cv2.filter2D(img1 ** 2, -1, kernel) - mu1_sq
    sigma2_sq = cv2.filter2D(img2 ** 2, -1, kernel) - mu2_sq
    sigma12 = cv2.filter2D(img1 * img2, -1, kernel) - mu1_mu2
    
    num = (2 * mu1_mu2 + C1) * (2 * sigma12 + C2)
    den = (mu1_sq + mu2_sq + C1) * (sigma1_sq + sigma2_sq + C2)
    
    ssim_map = num / (den + 1e-8)
    return float(np.mean(ssim_map))

def score_visual_quality(
    bg_img: Image.Image,
    fg_img: Image.Image,
    mask: Image.Image,
    object_mask: Image.Image | None = None
) -> dict:
    """
    Calculates Visual Score based on boundary SSIM, shadow presence, and Laplacian sharpness.
    """
    w, h = bg_img.size
    fg_resized = fg_img.resize((w, h))
    mask_resized = mask.resize((w, h)).convert("L")
    
    bg_np = np.array(bg_img.convert("L"))
    fg_np = np.array(fg_resized.convert("L"))
    mask_arr = np.array(mask_resized)
    
    # 1. Считаем SSIM по контуру маски (граница +- 5 пикселей)
    kernel_dilate = np.ones((11, 11), np.uint8)
    dilated_mask = cv2.dilate(mask_arr, kernel_dilate, iterations=1)
    
    kernel_erode = np.ones((11, 11), np.uint8)
    eroded_mask = cv2.erode(mask_arr, kernel_erode, iterations=1)
    
    border_zone = np.logical_and(dilated_mask > 127, eroded_mask <= 127)
    
    if np.any(border_zone):
        ssim_val = calculate_ssim(bg_np, fg_np)
        # Оценка шва (S_seam)
        if ssim_val >= 0.85:
            s_seam = 1.0
        else:
            s_seam = max(0.0, 1.0 - (0.85 - ssim_val) * 5)
    else:
        ssim_val = 1.0
        s_seam = 1.0
        
    # 2. Оценка теней (S_shadow)
    s_shadow = 1.0
    shadow_ratio = 0.0
    if object_mask:
        obj_mask_resized = object_mask.resize((w, h)).convert("L")
        obj_arr = np.array(obj_mask_resized)
        shadow_zone = np.logical_and(mask_arr > 127, obj_arr <= 127)
        
        if np.any(shadow_zone):
            bg_shadow_mean = np.mean(bg_np[shadow_zone])
            fg_shadow_mean = np.mean(fg_np[shadow_zone])
            if bg_shadow_mean > 0:
                shadow_ratio = (bg_shadow_mean - fg_shadow_mean) / bg_shadow_mean
                # Ожидаем снижение яркости на 12-30%
                if 0.12 <= shadow_ratio <= 0.35:
                    s_shadow = 1.0
                elif shadow_ratio < 0.12:
                    s_shadow = max(0.0, shadow_ratio / 0.12)
                else:
                    s_shadow = 0.8  # Слишком темная тень
            else:
                s_shadow = 1.0
        else:
            s_shadow = 1.0
            
    # 3. Оценка четкости (S_blur)
    laplacian_var = float(cv2.Laplacian(fg_np, cv2.CV_64F).var())
    if laplacian_var >= 100.0:
        s_blur = 1.0
    else:
        s_blur = max(0.0, laplacian_var / 100.0)
        
    # Итоговый VS
    vs = 0.4 * s_seam + 0.3 * s_shadow + 0.3 * s_blur
    
    return {
        "visual_score": round(vs, 3),
        "ssim_border": round(ssim_val, 3),
        "s_seam": round(s_seam, 3),
        "shadow_ratio": round(shadow_ratio, 3),
        "s_shadow": round(s_shadow, 3),
        "laplacian_var": round(laplacian_var, 3),
        "s_blur": round(s_blur, 3),
    }

if __name__ == "__main__":
    print("=== RoomAI v2 Visual Validation Simulator ===")
    
    # Создаем фейковые картинки для проверки
    bg = Image.new("RGB", (256, 256), (200, 200, 200))
    fg = Image.new("RGB", (256, 256), (195, 195, 195))  # Слегка темнее
    
    mask = Image.new("L", (256, 256), 0)
    # Маска круглая в центре
    mask_np = np.zeros((256, 256), dtype=np.uint8)
    cv2.circle(mask_np, (128, 128), 50, 255, -1)
    mask = Image.fromarray(mask_np)
    
    obj_mask_np = np.zeros((256, 256), dtype=np.uint8)
    cv2.circle(obj_mask_np, (128, 128), 40, 255, -1)
    obj_mask = Image.fromarray(obj_mask_np)
    
    results = score_visual_quality(bg, fg, mask, obj_mask)
    print("Simulation Results:")
    for k, v in results.items():
        print(f"  {k}: {v}")
