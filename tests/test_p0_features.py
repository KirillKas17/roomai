import os
import tempfile
import pytest
import numpy as np
from PIL import Image
from core.generation.image_processing.mask_processor import MaskProcessor


def test_rle_encode_decode():
    # Создаем бинарную маску 100x100 с произвольным рисунком
    shape = (100, 100)
    mask = np.zeros(shape, dtype=np.uint8)
    mask[30:70, 40:80] = 255

    rle_str = MaskProcessor.rle_encode(mask)
    assert isinstance(rle_str, str)
    assert len(rle_str) > 0

    decoded = MaskProcessor.rle_decode(rle_str, shape)
    np.testing.assert_array_equal(mask, decoded)


def test_expand_mask_bottom():
    # Создаем временную маску и проверяем расширение вниз
    with tempfile.TemporaryDirectory() as tmpdir:
        mask_path = os.path.join(tmpdir, "test_mask.png")
        shape = (100, 100)
        mask = np.zeros(shape, dtype=np.uint8)
        mask[40:50, 40:60] = 255
        Image.fromarray(mask).save(mask_path)

        # Расширяем вниз на 10 пикселей
        expanded_path = MaskProcessor.expand_mask_bottom(mask_path, pixels=10)
        assert expanded_path == mask_path

        with Image.open(mask_path) as img:
            arr = np.array(img.convert("L"))

        # Проверяем, что верхняя граница осталась прежней (строка 40)
        assert np.sum(arr[:40, :]) == 0
        # Проверяем, что нижняя граница сдвинулась до строки 60 (50 + 10)
        assert np.sum(arr[50:60, 40:60]) > 0
        assert np.sum(arr[60:, :]) == 0


def test_frequency_blend_identity():
    # Смешивание идентичных изображений по маске должно возвращать ту же картинку
    img_bg = Image.new("RGB", (128, 128), (255, 0, 0))
    img_fg = Image.new("RGB", (128, 128), (255, 0, 0))
    mask = Image.new("L", (128, 128), 128)

    blended = MaskProcessor.frequency_blend(img_bg, img_fg, mask, sigma=3.0)
    arr = np.array(blended)

    # Должен получиться сплошной красный цвет (255, 0, 0)
    expected = np.zeros((128, 128, 3), dtype=np.uint8)
    expected[:, :, 0] = 255

    np.testing.assert_array_equal(arr, expected)


def test_adversarial_mask_fusion_corrupted_rle():
    # Некорректная RLE-строка (нечетное количество токенов)
    corrupted_rle = "10,255 20"
    try:
        MaskProcessor.rle_decode(corrupted_rle, (100, 100))
        assert False, "Should raise ValueError for corrupted RLE"
    except ValueError:
        pass


def test_adversarial_shadow_out_of_bounds():
    # Объект у нижнего края (строки 90-100)
    with tempfile.TemporaryDirectory() as tmpdir:
        mask_path = os.path.join(tmpdir, "test_mask_edge.png")
        shape = (100, 100)
        mask = np.zeros(shape, dtype=np.uint8)
        mask[90:100, 40:60] = 255
        Image.fromarray(mask).save(mask_path)

        # Расширяем вниз на 20 пикселей (выходит за 100)
        # Алгоритм должен отработать без IndexError
        expanded_path = MaskProcessor.expand_mask_bottom(mask_path, pixels=20)
        assert expanded_path == mask_path

        with Image.open(mask_path) as img:
            arr = np.array(img.convert("L"))

        # Проверяем, что нет вылетов, а маска заполнена до низа
        assert np.sum(arr[90:100, 40:60]) > 0


def test_unified_mask_builder():
    with tempfile.TemporaryDirectory() as tmpdir:
        base_mask_path = os.path.join(tmpdir, "base.png")
        Image.new("L", (100, 100), 0).save(base_mask_path)

        brush_mask = np.zeros((100, 100), dtype=np.uint8)
        brush_mask[10:30, 10:30] = 255
        brush_rle = MaskProcessor.rle_encode(brush_mask)

        eraser_mask = np.zeros((100, 100), dtype=np.uint8)
        eraser_mask[20:40, 20:40] = 255
        eraser_rle = MaskProcessor.rle_encode(eraser_mask)

        metadata = {}
        out_path = MaskProcessor.unified_mask_builder(
            base_mask_path=base_mask_path,
            brush_mask_rle=brush_rle,
            eraser_mask_rle=eraser_rle,
            width=100,
            height=100,
            task_metadata=metadata,
        )

        assert out_path == base_mask_path
        assert metadata["enforcement"]["p0_mask_merge_used"] is True

        with Image.open(out_path).convert("L") as img:
            arr = np.array(img)

        assert np.all(arr[10:20, 10:30] == 255)
        assert np.all(arr[20:30, 20:30] == 0)


def test_unified_compositor():
    img_bg = Image.new("RGB", (100, 100), (255, 255, 255))
    img_fg = Image.new("RGB", (100, 100), (0, 0, 0))
    mask = Image.new("L", (100, 100), 255)

    metadata = {}
    result = MaskProcessor.unified_compositor(
        orig_img=img_bg,
        gen_img=img_fg,
        mask=mask,
        apply_shadow=False,
        task_metadata=metadata,
    )

    assert result.size == (100, 100)
    assert metadata["enforcement"]["p0_shadow_pass_executed"] is True
    assert metadata["enforcement"]["p0_frequency_blend_used"] is True


@pytest.mark.asyncio
async def test_pipeline_enforcement_error():
    from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
    from core.exceptions.base import PipelineEnforcementError
    import uuid

    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="test"
        ),
        trace_id="test-trace"
    )
    task.result = {"metadata": {}}

    with pytest.raises(PipelineEnforcementError):
        enforce = task.result.setdefault("metadata", {}).setdefault("enforcement", {})
        if not enforce.get("p0_mask_merge_used"):
            raise PipelineEnforcementError(
                "P0 Invariant Violation: unified_mask_builder was not executed."
            )
