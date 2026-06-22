import os
import numpy as np
from PIL import Image
from core.generation.image_processing.mask_processor import MaskProcessor

def test_adaptive_feathering_radius_calculation(tmp_path):
    mask_path = str(tmp_path / "adaptive_mask.png")
    mask_arr = np.zeros((300, 300), dtype=np.uint8)
    # Draw a 50x50 white square (area = 2500 pixels)
    mask_arr[100:150, 100:150] = 255
    Image.fromarray(mask_arr).save(mask_path)

    # Formula check:
    # sqrt(2500) = 50.
    # 50 * 0.02 = 1.0.
    # r = max(3, floor(1.0)) = 3.
    # Let's run it.
    res_path = MaskProcessor.apply_adaptive_feathering(mask_path)
    assert os.path.exists(res_path)

    # Check that mask was smoothed
    with Image.open(res_path).convert("L") as img:
        arr = np.array(img)
        # Bnd values should be soft (not just 0 and 255)
        unique_vals = np.unique(arr)
        assert len(unique_vals) > 2  # Has intermediate gray pixels now
