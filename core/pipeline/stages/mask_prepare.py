import os
import uuid
from PIL import Image
import numpy as np

from api.dto.models import PipelineStage, TaskDTO
from core.generation.image_processing.mask_processor import MaskProcessor
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.scene_analysis.structural_detector import StructuralDetector
from core.logging.logger import get_logger

logger = get_logger()


def _resize_mask_array(mask_arr: np.ndarray, width: int, height: int) -> np.ndarray:
    """Приводит маску к размеру исходного изображения перед объединением."""
    if mask_arr.shape == (height, width):
        return mask_arr
    return np.array(
        Image.fromarray(mask_arr).resize((width, height), Image.Resampling.NEAREST)
    )


def _merge_mask_arrays(
    base: np.ndarray, addition: np.ndarray, width: int, height: int
) -> np.ndarray:
    """Безопасно объединяет две маски одного целевого разрешения."""
    base = _resize_mask_array(base, width, height)
    addition = _resize_mask_array(addition, width, height)
    return np.maximum(base, addition)


async def prepare_mask_for_action(ctx: PipelineContext, task: TaskDTO, action: dict, image_path: str) -> str | None:
    """
    Generates a targeted mask for a single Sequential Pipeline action (e.g. replacing a sofa, recoloring a wall).
    """
    if not image_path or not os.path.exists(image_path):
        return None

    action_name = action.get("action")
    targets = action.get("targets", [])
    scope = action.get("scope", "global")

    if scope == "global" or action_name in ("improve_lighting", "change_style", "full_redesign"):
        logger.info(f"Action '{action_name}' is global. No targeted mask required.")
        return None

    # Создаем пустой массив маски
    with Image.open(image_path) as img:
        width, height = img.size

    mask_arr = np.zeros((height, width), dtype=np.uint8)
    any_mask_added = False

    for target in targets:
        # 1. Защита/выделение поверхностей SegFormer (walls, floor, ceiling)
        if target.lower() in ("wall", "walls", "floor", "flooring", "ceiling"):
            try:
                surface_type = "wall" if "wall" in target.lower() else ("floor" if "floor" in target.lower() else "ceiling")
                from core.providers.registry import ProviderType
                seg_provider = ctx.registry.get(ProviderType.VISION, "segmentation")
                surf_mask_path = await seg_provider.segment_surface(image_path, surface_type)
                if os.path.exists(surf_mask_path):
                    with Image.open(surf_mask_path) as m_img:
                        m_arr = np.array(m_img.convert("L"))
                        mask_arr = _merge_mask_arrays(mask_arr, m_arr, width, height)
                        any_mask_added = True
            except Exception as e:
                logger.error(f"Auto-segmenting surface {target} failed: {e}")

        # 2. Выделение объектов YOLO + SAM2
        else:
            try:
                from providers.vision.object_detection.yolo_provider import YOLOProvider
                from core.providers.registry import ProviderType

                yolo = YOLOProvider.get_instance()
                sam = ctx.registry.get(ProviderType.VISION, "sam")

                if not sam:
                    logger.error("SAM provider not found in registry")
                    continue

                detected = await yolo.detect(image_path)
                for obj in detected:
                    if obj["label"].lower() == target.lower() and obj["confidence"] > 0.35:
                        x1, y1, x2, y2 = obj["bbox"]
                        cx, cy = int((x1 + x2) / 2), int((y1 + y2) / 2)

                        sam_mask_path = await sam.click_segmentation(image_path, [{"x": cx, "y": cy, "label": 1}])
                        if os.path.exists(sam_mask_path):
                            with Image.open(sam_mask_path) as m_img:
                                m_arr = np.array(m_img.convert("L"))
                                mask_arr = _merge_mask_arrays(mask_arr, m_arr, width, height)
                                any_mask_added = True
                            break
            except Exception as e:
                logger.error(f"Auto-segmenting object {target} failed: {e}")

    if not any_mask_added:
        return None

    # Сохраняем маску
    mask_dir = os.path.join(ctx.config.get("storage.root", "data"), "masks")
    os.makedirs(mask_dir, exist_ok=True)
    mask_path = os.path.join(mask_dir, f"step_{action_name}_{uuid.uuid4().hex[:8]}.png")
    Image.fromarray(mask_arr).save(mask_path)

    # Сглаживание и расширение маски
    try:
        MaskProcessor.apply_adaptive_feathering(mask_path)
    except Exception as e:
        logger.error(f"Targeted mask adaptive feathering failed: {e}")

    logger.info(f"Targeted mask for action '{action_name}' generated: {mask_path}")
    return mask_path


class MaskPrepareStage(BaseStageHandler):
    stage = PipelineStage.MASK_PREPARE

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        # Исходные размеры
        img_local = (
            ctx.asset_manager.get_local_path(task.payload.image_path)
            if task.payload.image_path
            else None
        )
        width, height = 512, 512
        if img_local and os.path.exists(img_local):
            with Image.open(img_local) as img:
                width, height = img.size

        base_mask_path = None
        if task.payload.mask_path:
            base_mask_path = ctx.asset_manager.get_local_path(task.payload.mask_path)
            task.result["metadata"]["mask_path"] = base_mask_path
        elif task.payload.intent == "full_redesign" and img_local:
            # Для полного редизайна создаем белую маску
            mask_dir = os.path.join(ctx.config.get("storage.root", "data"), "masks")
            os.makedirs(mask_dir, exist_ok=True)
            base_mask_path = os.path.join(
                mask_dir, f"full_redesign_white_{uuid.uuid4().hex[:8]}.png"
            )
            # Создаем полностью белое изображение
            white_mask = Image.fromarray(np.ones((height, width), dtype=np.uint8) * 255)
            white_mask.save(base_mask_path)
            task.result["metadata"]["mask_path"] = base_mask_path
            logger.info(f"[Window Protection] Created white base mask for full redesign: {base_mask_path}")

        # Логика авто-сборки маски по действиям (обратная совместимость)
        intel = task.result.get("metadata", {}).get("intelligence", {})
        if intel and not base_mask_path and img_local:
            actions = intel.get("actions", [])
            if os.path.exists(img_local):
                combined_mask_arr = None
                for act in actions:
                    act_mask_path = await prepare_mask_for_action(ctx, task, act, img_local)
                    if act_mask_path and os.path.exists(act_mask_path):
                        with Image.open(act_mask_path) as m_img:
                            m_arr = np.array(m_img.convert("L"))
                        if combined_mask_arr is None:
                            combined_mask_arr = _resize_mask_array(m_arr, width, height)
                        else:
                            combined_mask_arr = _merge_mask_arrays(
                                combined_mask_arr, m_arr, width, height
                            )

                if combined_mask_arr is not None:
                    mask_dir = os.path.join(ctx.config.get("storage.root", "data"), "masks")
                    os.makedirs(mask_dir, exist_ok=True)
                    base_mask_path = os.path.join(
                        mask_dir, f"auto_combined_{uuid.uuid4().hex[:8]}.png"
                    )
                    Image.fromarray(combined_mask_arr).save(base_mask_path)
                    task.result["metadata"]["mask_path"] = base_mask_path

        # Дополнительная защита геометрии/архитектуры
        detector = StructuralDetector()
        protected_mask_path = task.payload.params.get("protected_mask_path")

        if not protected_mask_path and task.payload.image_path:
            is_conservative = (
                intel.get("conservative_mode", False)
                or intel.get("decision", {}).get("preserve_geometry", False)
            )
            if task.payload.preserve_geometry or task.payload.intent == "full_redesign" or is_conservative:
                structural_mask = await detector.generate_structural_mask(task.payload.image_path)
                if structural_mask:
                    protected_mask_path = structural_mask

        if protected_mask_path:
            protected_mask_path = ctx.asset_manager.get_local_path(protected_mask_path)
            task.result["metadata"]["protected_mask_path"] = protected_mask_path

        # Ограничения окон/дверей
        constraints_mask_path = None
        if img_local:
            constraints = intel.get("constraints", {})
            if not isinstance(constraints, dict) and constraints:
                constraints = getattr(constraints, "model_dump", lambda: {})()

            protected_labels = []
            if constraints.get("preserve_windows", True):
                protected_labels.extend(["windowpane", "window"])
            if constraints.get("preserve_doors", True):
                protected_labels.extend(["door", "doorpane"])
            if constraints.get("preserve_plumbing", True):
                protected_labels.extend(
                    ["sink", "bathtub", "toilet", "refrigerator", "plumbing"]
                )

            if protected_labels:
                try:
                    from core.providers.registry import ProviderType
                    seg_provider = ctx.registry.get(ProviderType.VISION, "segmentation")
                    await seg_provider._ensure_model_loaded()
                    image = Image.open(img_local).convert("RGB")
                    w, h = image.size

                    import asyncio
                    results = await asyncio.to_thread(seg_provider.pipe, image)
                    protected_mask_arr = np.zeros((h, w), dtype=np.uint8)
                    found_protected = False

                    for segment in results:
                        label = segment["label"].lower()
                        if any(l in label for l in protected_labels):
                            seg_mask = segment["mask"].resize((w, h), Image.Resampling.NEAREST)
                            mask_arr = np.array(seg_mask).astype(np.uint8)
                            if mask_arr.max() == 1:
                                mask_arr = mask_arr * 255
                            protected_mask_arr = np.maximum(protected_mask_arr, mask_arr)
                            found_protected = True

                    if found_protected:
                        mask_dir = os.path.join(ctx.config.get("storage.root", "data"), "masks")
                        os.makedirs(mask_dir, exist_ok=True)
                        constraints_mask_path = os.path.join(
                            mask_dir, f"constraints_{uuid.uuid4().hex[:8]}.png"
                        )
                        from PIL import ImageFilter
                        img_blurred = Image.fromarray(protected_mask_arr).filter(
                            ImageFilter.GaussianBlur(radius=5)
                        )
                        img_blurred.save(constraints_mask_path)
                except Exception as e:
                    logger.error(f"Failed to apply constraints protection: {e}")

        # Вызываем единую точку сборки маски
        try:
            final_mask = MaskProcessor.unified_mask_builder(
                base_mask_path=base_mask_path,
                brush_mask_rle=task.payload.brush_mask_rle,
                eraser_mask_rle=task.payload.eraser_mask_rle,
                width=width,
                height=height,
                protected_mask_path=protected_mask_path,
                constraints_mask_path=constraints_mask_path,
                task_metadata=task.result["metadata"],
            )
            task.result["metadata"]["mask_path"] = final_mask
            if final_mask and os.path.exists(final_mask) and task.payload.intent == "remove_object":
                try:
                    expanded_img = MaskProcessor.expand_mask(final_mask, pixels=12)
                    if expanded_img:
                        expanded_img.save(final_mask)
                        logger.info(f"[Remove Object] Expanded removal mask by 12px for: {final_mask}")
                except Exception as e:
                    logger.error(f"Failed to expand removal mask: {e}")

            # Apply adaptive feathering for all local editing masks
            if final_mask and os.path.exists(final_mask) and task.payload.intent != "full_redesign":
                try:
                    MaskProcessor.apply_adaptive_feathering(final_mask)
                    logger.info(f"[Mask Feathering] Applied adaptive feathering to final mask: {final_mask}")
                except Exception as e:
                    logger.error(f"Failed to apply adaptive feathering to final mask: {e}")
        except Exception as e:
            logger.error(f"Unified mask builder failed: {e}")
            final_mask = base_mask_path

        # Внедряем автоматическое расширение маски вниз для напольной мебели (Contact Shadows)
        if final_mask and os.path.exists(final_mask) and task.payload.image_path:
            try:
                bbox = MaskProcessor.get_mask_bounding_box(final_mask)
                if bbox:
                    from providers.vision.object_detection.yolo_provider import YOLOProvider
                    yolo = YOLOProvider.get_instance()
                    img_local = ctx.asset_manager.get_local_path(task.payload.image_path)
                    detected = await yolo.detect(img_local)

                    is_floor_item = False
                    floor_classes = {"chair", "sofa", "bed", "table", "couch", "dining table"}
                    for obj in detected:
                        if obj["label"].lower() in floor_classes and obj["confidence"] > 0.35:
                            ox1, oy1, ox2, oy2 = obj["bbox"]
                            if not (
                                bbox[2] < ox1 or bbox[0] > ox2 or bbox[3] < oy1 or bbox[1] > oy2
                            ):
                                is_floor_item = True
                                break

                    if not is_floor_item:
                        if bbox[3] / height > 0.5:
                            is_floor_item = True
                            logger.info(
                                f"[Contact Shadow Fallback] Object bottom Y={bbox[3]} "
                                f"(ratio={bbox[3] / height:.2f} > 0.5) is assumed to be a floor item."
                            )

                    if is_floor_item:
                        import shutil
                        orig_mask_copy = final_mask.replace(".png", "_orig_obj.png")
                        shutil.copy(final_mask, orig_mask_copy)
                        task.result["metadata"]["object_mask_path"] = orig_mask_copy

                        h_bbox = bbox[3] - bbox[1]
                        MaskProcessor.expand_mask_bottom(final_mask, pixels=int(h_bbox * 0.15))
                        logger.info(
                            f"[Contact Shadow] Expanded floor furniture mask bottom by "
                            f"{int(h_bbox * 0.15)}px."
                        )
            except Exception as e:
                logger.error(f"Failed to apply contact shadow mask expansion: {e}")
