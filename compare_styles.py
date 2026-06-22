"""VERIFICATION: Compare Horde outputs for different styles (not against input)"""
from pathlib import Path
from PIL import Image
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent
AUDIT_DIR = PROJECT_ROOT / "data" / "audit_phase13"
RESULTS_DIR = PROJECT_ROOT / "data" / "results"

# Files from the successful server run (most recent 4 relight files)
style_files = [
    (RESULTS_DIR / "relight_812f601d.png", "luxury"),
    (RESULTS_DIR / "relight_bd763e50.png", "scandinavian"),
    (RESULTS_DIR / "relight_da5ef638.png", "loft"),
    (RESULTS_DIR / "relight_a5ccb2eb.png", "japandi"),
]

for f, label in style_files:
    img = Image.open(f)
    arr = np.array(img)
    print(f"{label}: size={img.size}, mean=({np.mean(arr[:,:,0]):.1f}, {np.mean(arr[:,:,1]):.1f}, {np.mean(arr[:,:,2]):.1f}), hash={hash(tuple(arr.flatten()[:100]))}")

print("\nPairwise comparison of style outputs:")
for i in range(len(style_files)):
    for j in range(i+1, len(style_files)):
        f1, l1 = style_files[i]
        f2, l2 = style_files[j]
        img1 = np.array(Image.open(f1).convert("RGB"))
        img2 = np.array(Image.open(f2).convert("RGB"))
        diff = np.abs(img1.astype(np.float32) - img2.astype(np.float32))
        changed = int(np.count_nonzero(diff > 10.0))
        total = diff.size // 3
        pct = (changed / total) * 100
        mu_a, mu_b = np.mean(img1), np.mean(img2)
        sigma_a, sigma_b = np.std(img1), np.std(img2)
        sigma_ab = np.mean((img1 - mu_a) * (img2 - mu_b))
        c1, c2 = 1e-4, 1e-4
        ssim = float(((2*mu_a*mu_b + c1) * (2*sigma_ab + c2)) / ((mu_a**2 + mu_b**2 + c1) * (sigma_a**2 + sigma_b**2 + c2)))
        print(f"  {l1} vs {l2}: changed={pct:.2f}%, ssim={ssim:.4f}")

# Also verify: compare scenario result files (relight) to input
INPUT = AUDIT_DIR / "test_input.png"
print("\nComparing outputs to input:")
for f, label in style_files:
    img1 = np.array(Image.open(INPUT).convert("RGB"))
    img2 = np.array(Image.open(f).convert("RGB"))
    diff = np.abs(img1.astype(np.float32) - img2.astype(np.float32))
    changed = int(np.count_nonzero(diff > 1.0))
    total = diff.size // 3
    pct = (changed / total) * 100
    mu_a, mu_b = np.mean(img1), np.mean(img2)
    sigma_a, sigma_b = np.std(img1), np.std(img2)
    sigma_ab = np.mean((img1 - mu_a) * (img2 - mu_b))
    c1, c2 = 1e-4, 1e-4
    ssim = float(((2*mu_a*mu_b + c1) * (2*sigma_ab + c2)) / ((mu_a**2 + mu_b**2 + c1) * (sigma_a**2 + sigma_b**2 + c2)))
    print(f"  {label}: changed={pct:.2f}%, ssim={ssim:.4f}")
