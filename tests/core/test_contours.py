import numpy as np
from PIL import Image
from core.vision.contours import extract_smooth_svg_path, clean_mask, smooth_points_to_svg, _svg_path_cache

def test_clean_mask_removes_noise():
    # Create a mask with a 20x20 square and some 1px isolated noise pixels
    mask = np.zeros((100, 100), dtype=np.uint8)
    mask[40:60, 40:60] = 255
    mask[10, 10] = 255
    mask[90, 90] = 255
    
    cleaned = clean_mask(mask)
    
    # Noise should be removed
    assert cleaned[10, 10] == 0
    assert cleaned[90, 90] == 0
    # Main square should be preserved
    assert cleaned[50, 50] == 255


def test_smooth_points_to_svg_format():
    points = [[10.0, 10.0], [50.0, 10.0], [50.0, 50.0], [10.0, 50.0]]
    svg = smooth_points_to_svg(points, tension=0.2)
    
    assert svg.startswith("M 10.0 10.0")
    assert "C" in svg
    assert svg.endswith("Z")


def test_extract_smooth_svg_path_pipeline(tmp_path):
    # Create a temporary mask image (a white circle in center)
    mask_img = Image.new("L", (256, 256), 0)
    import math
    for y in range(256):
        for x in range(256):
            if math.sqrt((x - 128)**2 + (y - 128)**2) < 50:
                mask_img.putpixel((x, y), 255)
                
    mask_path = str(tmp_path / "test_mask.png")
    mask_img.save(mask_path)
    
    # Clear cache first to test full run
    _svg_path_cache.clear()
    
    # Run pipeline
    svg_path = extract_smooth_svg_path(mask_path)
    
    assert svg_path != ""
    assert svg_path.startswith("M")
    assert "C" in svg_path
    assert svg_path.endswith("Z")
    
    # Assert cache is populated
    assert len(_svg_path_cache) == 1
    
    # Run second time - should hit cache
    cached_path = extract_smooth_svg_path(mask_path)
    assert cached_path == svg_path
