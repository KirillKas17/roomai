import os
import pytest
import numpy as np
import torch
from PIL import Image
from providers.vision.sam_provider import SAMProvider
from core.generation.runtime_cache import RuntimeCache

class MockPredictor:
    def __init__(self):
        self._is_image_set = False
        self._features = {"image_embed": torch.zeros((1, 256, 64, 64)), "high_res_feats": [torch.zeros((1, 64, 128, 128))]}

    def set_image(self, image_np):
        self._is_image_set = True

    def predict(self, point_coords, point_labels, multimask_output=False, **kwargs):
        # Return a dummy mask (height 100, width 100)
        mask = np.zeros((100, 100), dtype=bool)
        mask[20:80, 20:80] = True
        return [mask], [0.99], None

@pytest.mark.asyncio
async def test_sam_provider_embedding_cache(tmp_path):
    """
    Ensures SAMProvider correctly offloads calculated image embeddings to CPU
    and restores them on subsequent requests for the same image.
    """
    provider = SAMProvider()
    # Mock model and predictor
    provider._model = object()
    provider.predictor = MockPredictor()
    provider.device = "cpu"
    
    # Create test image
    img_path = str(tmp_path / "test_image.png")
    img = Image.fromarray(np.ones((100, 100, 3), dtype=np.uint8) * 255)
    img.save(img_path)
    
    # First segment call
    points = [{"x": 50, "y": 50, "label": 1}]
    mask_path_1 = await provider.click_segmentation(img_path, points)
    assert os.path.exists(mask_path_1)
    
    # Check if features were saved in RuntimeCache
    cache = RuntimeCache.get_instance()
    img_hash = cache.get_file_hash(img_path)
    cache_key = f"sam_feats_{img_hash}"
    
    cached_feats = cache.get(cache_key)
    assert cached_feats is not None
    assert "image_embed" in cached_feats["features"]
    # Tensors in cache should be on CPU
    assert cached_feats["features"]["image_embed"].device.type == "cpu"
    
    # Simulate model reload (which happens during model swapping in Lifecycle Manager)
    provider._model_just_loaded = True
    provider._last_image_path = None
    provider.predictor = MockPredictor() # fresh predictor state
    
    # Second segment call for same image
    mask_path_2 = await provider.click_segmentation(img_path, points)
    assert os.path.exists(mask_path_2)
    
    # Predictor should have restored image features
    assert provider.predictor._is_image_set is True
    
    # Cleanup
    if os.path.exists(mask_path_1):
        os.remove(mask_path_1)
    if os.path.exists(mask_path_2):
        os.remove(mask_path_2)
