import numpy as np
from PIL import Image
from core.generation.image_processing.mask_processor import MaskProcessor

def test_mask_bounding_box_calculation(tmp_path):
    # 1. Create a dummy mask with a small white rectangle
    mask_path = str(tmp_path / "test_mask.png")
    mask_arr = np.zeros((200, 200), dtype=np.uint8)
    # White box between coordinates (x: 40-80, y: 60-110)
    mask_arr[60:110, 40:80] = 255
    Image.fromarray(mask_arr).save(mask_path)
    
    # Calculate bbox
    bbox = MaskProcessor.get_mask_bounding_box(mask_path)
    assert bbox == (40, 60, 79, 109)

def test_compute_crop_box():
    # Large image W=1000, H=1000
    image_size = (1000, 1000)
    # Target object bbox
    bbox = (200, 300, 400, 500)
    
    crop_box = MaskProcessor.compute_crop_box(image_size, bbox, padding_ratio=0.5)
    
    # Obj size: w=200, h=200. Center: cx=300, cy=400.
    # Max size = 200 * (1 + 0.5*2) = 400.
    # Left = 300 - 400/2 = 100. Top = 400 - 400/2 = 200.
    # Right = 500, Bottom = 600.
    assert crop_box == (100, 200, 500, 600)
    # Should be square
    assert (crop_box[2] - crop_box[0]) == (crop_box[3] - crop_box[1])

def test_compute_crop_box_out_of_bounds():
    # Small image W=300, H=300
    image_size = (300, 300)
    # Target near the top-left boundary
    bbox = (10, 10, 50, 50)
    
    crop_box = MaskProcessor.compute_crop_box(image_size, bbox, padding_ratio=0.5)
    
    # Should be shifted to fit within (0, 0, 300, 300) while remaining square
    assert crop_box[0] >= 0
    assert crop_box[1] >= 0
    assert crop_box[2] <= 300
    assert crop_box[3] <= 300
    assert (crop_box[2] - crop_box[0]) == (crop_box[3] - crop_box[1])
