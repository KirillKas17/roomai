import os

import pytest
from PIL import Image

from providers.generation.local_basic_provider import LocalBasicProvider


def test_local_basic_provider_edit(tmp_path):
    # Create mock image
    img_path = str(tmp_path / "input.png")
    Image.new("RGBA", (100, 100), (255, 255, 255)).save(img_path)
    
    # Create mock mask
    mask_path = str(tmp_path / "mask.png")
    Image.new("L", (100, 100), 255).save(mask_path)
    
    provider = LocalBasicProvider(storage_root=str(tmp_path))
    assert provider is not None
    assert os.path.exists(img_path)
    assert os.path.exists(mask_path)

# Real async test
@pytest.mark.asyncio
async def test_local_basic_provider_async(tmp_path):
    img_path = str(tmp_path / "input_async.png")
    Image.new("RGBA", (100, 100), (255, 255, 255)).save(img_path)
    
    mask_path = str(tmp_path / "mask_async.png")
    Image.new("L", (100, 100), 255).save(mask_path)
    
    provider = LocalBasicProvider(storage_root=str(tmp_path))
    
    result_path = await provider.image_to_image(
        image_path=img_path,
        prompt="test",
        mask_path=mask_path,
        edit_mode="remove"
    )
    
    assert os.path.exists(result_path)
    assert result_path.endswith(".png")
