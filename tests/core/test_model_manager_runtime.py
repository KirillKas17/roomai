import torch

from core.generation import model_manager as model_manager_module
from core.generation.model_manager import ModelManager


def _manager_with_precision(precision: str = "auto") -> ModelManager:
    manager = ModelManager()
    manager.config.config_dict.setdefault("generation", {})["precision"] = precision
    return manager


def test_auto_precision_uses_float32_for_gtx_16_series(monkeypatch):
    manager = _manager_with_precision("auto")
    manager.device = "cuda"

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(
        torch.cuda, "get_device_name", lambda index=0: "NVIDIA GeForce GTX 1660 SUPER"
    )

    assert manager._select_torch_dtype() is torch.float32


def test_img2img_pipeline_type_loads_img2img_pipeline(monkeypatch):
    calls = []

    class FakeScheduler:
        config = {}

    class FakePipeline:
        kind = "base"

        def __init__(self):
            self.scheduler = FakeScheduler()

        @classmethod
        def from_pretrained(cls, model_id, **kwargs):
            calls.append((cls.kind, model_id, kwargs))
            return cls()

        def to(self, device):
            self.device = device
            return self

    class FakeTxt2ImgPipeline(FakePipeline):
        kind = "txt2img"

    class FakeImg2ImgPipeline(FakePipeline):
        kind = "img2img"

    monkeypatch.setattr(model_manager_module, "AutoPipelineForText2Image", FakeTxt2ImgPipeline)
    monkeypatch.setattr(
        model_manager_module, "AutoPipelineForImage2Image", FakeImg2ImgPipeline
    )
    monkeypatch.setattr(
        model_manager_module.DPMSolverMultistepScheduler,
        "from_config",
        lambda config, **kwargs: FakeScheduler(),
    )

    manager = _manager_with_precision("fp32")
    manager.device = "cpu"
    manager.low_vram = False

    manager.load_pipeline("test-model", pipeline_type="img2img")

    assert calls[0][0] == "img2img"


def test_auto_precision_keeps_float16_for_supported_cuda_gpu(monkeypatch):
    manager = _manager_with_precision("auto")
    manager.device = "cuda"

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "get_device_name", lambda index=0: "NVIDIA GeForce RTX 3060")

    assert manager._select_torch_dtype() is torch.float16


def test_auto_precision_uses_float32_when_cuda_is_unavailable(monkeypatch):
    manager = _manager_with_precision("auto")
    manager.device = "cuda"

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    assert manager._select_torch_dtype() is torch.float32
