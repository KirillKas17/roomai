import os
import uuid
from PIL import Image
from core.logging.logger import get_logger
from core.generation.incremental_engine import DirtyRegionCompiler
from core.generation.image_processing.mask_processor import MaskProcessor

logger = get_logger()

class MaskPipelineService:
    """
    Handles mask scaling, cropping calculations (dirty region compilation),
    and execution of the unified compositor to combine generated output back to original frames.
    """

    def get_dirty_crop_box(self, session, targets, orig_size, default_bbox, padding_ratio=0.15) -> list[int]:
        """Calculates cropped bounding box for incremental/partial generation."""
        if session and session.active_graph and session.active_graph.nodes:
            modified_nodes = [
                node for node in session.active_graph.nodes 
                if node.node_uuid in targets or node.object_id in targets or node.object_id == session.selected_object_id
            ]
            if modified_nodes:
                padding_px = int(max(orig_size) * padding_ratio)
                padding_px = max(32, min(padding_px, 128))
                x1, y1, x2, y2 = DirtyRegionCompiler.compile_dirty_bbox(
                    modified_nodes=modified_nodes,
                    all_nodes=session.active_graph.nodes,
                    image_size=orig_size,
                    padding=padding_px
                )
                logger.info(f"Incremental Engine: compiled dirty bbox {x1, y1, x2, y2} using {len(modified_nodes)} nodes.")
                return [x1, y1, x2, y2]
                
        return MaskProcessor.compute_crop_box(orig_size, default_bbox, padding_ratio=padding_ratio)

    def crop_and_resize(
        self,
        image_path: str,
        mask_path: str,
        crop_box: list[int],
        target_res: int,
        storage_root: str
    ) -> tuple[str, str]:
        """Crops and resizes both the input image and the mask for regional inpainting."""
        mask_dir = os.path.join(storage_root, "masks")
        os.makedirs(mask_dir, exist_ok=True)

        # 1. Crop & resize image
        temp_crop_img_path = os.path.join(mask_dir, f"crop_img_{uuid.uuid4().hex[:8]}.png")
        with Image.open(image_path) as orig_img:
            crop_img = orig_img.crop(crop_box)
            crop_img_resized = crop_img.resize((target_res, target_res), Image.Resampling.LANCZOS)
            crop_img_resized.save(temp_crop_img_path)

        # 2. Crop & resize mask
        temp_crop_mask_path = os.path.join(mask_dir, f"crop_mask_{uuid.uuid4().hex[:8]}.png")
        with Image.open(mask_path) as orig_mask:
            crop_mask = orig_mask.crop(crop_box)
            crop_mask_resized = crop_mask.resize((target_res, target_res), Image.Resampling.NEAREST)
            crop_mask_resized.save(temp_crop_mask_path)

        return temp_crop_img_path, temp_crop_mask_path

    def composite_region(
        self,
        original_image_path: str,
        generated_crop_path: str,
        crop_box: list[int],
        step_mask_path: str,
        object_mask_path: str | None,
        shadow_factor: float,
        task_metadata: dict,
        storage_root: str
    ) -> str:
        """Blends a generated cropped region back into the original image using the unified compositor."""
        with Image.open(original_image_path) as orig_img:
            with Image.open(generated_crop_path) as gen_crop:
                crop_w = crop_box[2] - crop_box[0]
                crop_h = crop_box[3] - crop_box[1]
                gen_crop_resized = gen_crop.resize((crop_w, crop_h), Image.Resampling.LANCZOS)
                
                crop_bg = orig_img.crop(crop_box)

                with Image.open(step_mask_path).convert("L") as exp_mask_img:
                    exp_mask_crop = exp_mask_img.crop(crop_box)

                apply_shadow = bool(object_mask_path and os.path.exists(object_mask_path))
                obj_mask_crop = None
                if apply_shadow:
                    with Image.open(object_mask_path).convert("L") as obj_mask_img:
                        obj_mask_crop = obj_mask_img.crop(crop_box)

                blended_crop = MaskProcessor.unified_compositor(
                    orig_img=crop_bg,
                    gen_img=gen_crop_resized,
                    mask=exp_mask_crop,
                    object_mask=obj_mask_crop,
                    apply_shadow=apply_shadow,
                    shadow_factor_val=shadow_factor,
                    task_metadata=task_metadata,
                )

                combined_img = orig_img.copy()
                combined_img.paste(blended_crop, (crop_box[0], crop_box[1]))

                results_dir = os.path.join(storage_root, "results")
                os.makedirs(results_dir, exist_ok=True)
                step_res_path = os.path.join(
                    results_dir,
                    f"step_combined_{uuid.uuid4().hex[:8]}.png",
                )
                combined_img.save(step_res_path)
                return step_res_path

    def composite_full_frame(
        self,
        original_image_path: str,
        generated_image_path: str,
        step_mask_path: str | None,
        object_mask_path: str | None,
        shadow_factor: float,
        task_metadata: dict
    ) -> None:
        """Blends a full frame generated image with the original image."""
        with Image.open(original_image_path) as orig_img:
            with Image.open(generated_image_path) as gen_img:
                if step_mask_path and os.path.exists(step_mask_path):
                    mask_img = Image.open(step_mask_path).convert("L")
                else:
                    mask_img = Image.new("L", orig_img.size, 255)

                apply_shadow = bool(object_mask_path and os.path.exists(object_mask_path))
                obj_mask_img = None
                if apply_shadow:
                    obj_mask_img = Image.open(object_mask_path).convert("L")

                final_composed = MaskProcessor.unified_compositor(
                    orig_img=orig_img,
                    gen_img=gen_img,
                    mask=mask_img,
                    object_mask=obj_mask_img,
                    apply_shadow=apply_shadow,
                    shadow_factor_val=shadow_factor,
                    task_metadata=task_metadata,
                )
                final_composed.save(generated_image_path)
