import pytest
from PIL import Image

from providers.generation.diffusers_provider import DiffusersProvider


@pytest.mark.asyncio
async def test_inpaint_passes_resolution_to_pipeline(tmp_path):
    image_path = tmp_path / "room.png"
    mask_path = tmp_path / "mask.png"
    Image.new("RGB", (512, 512), (128, 128, 128)).save(image_path)
    Image.new("L", (512, 512), 255).save(mask_path)

    calls = []

    class FakeResult:
        def __init__(self, image):
            self.images = [image]

    class FakePipe:
        def __call__(self, **kwargs):
            calls.append(kwargs)
            return FakeResult(Image.new("RGB", (kwargs["width"], kwargs["height"]), (16, 32, 48)))

    provider = DiffusersProvider()
    provider.storage_root = str(tmp_path)
    provider.model_manager.load_pipeline = lambda *args, **kwargs: FakePipe()

    result_path = await provider.image_to_image(
        image_path=str(image_path),
        mask_path=str(mask_path),
        prompt="modern realistic interior",
        resolution=256,
        steps=1,
    )

    assert calls[0]["width"] == 256
    assert calls[0]["height"] == 256
    assert Image.open(result_path).size == (256, 256)
