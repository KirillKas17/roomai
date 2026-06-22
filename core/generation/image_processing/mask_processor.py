import os
import re

import cv2
import numpy as np
from PIL import Image, ImageFilter

from core.logging.logger import get_logger

logger = get_logger()

class MaskProcessor:
    @staticmethod
    def load_binary_mask(mask_path: str) -> Image.Image:
        """
        Loads a mask from file and converts it into a binary format (L mode, values 0 or 255).
        Correctly handles RGBA transparent masks by thresholding the alpha channel.
        """
        if not os.path.exists(mask_path):
            raise FileNotFoundError(f"Mask file not found: {mask_path}")
            
        with Image.open(mask_path) as img:
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba_img = img.convert("RGBA")
                alpha = rgba_img.split()[-1]
                return alpha.point(lambda p: 255 if p > 10 else 0)
            
            transparent_suffix = "_transparent.png"
            if mask_path.endswith(transparent_suffix):
                orig_path = mask_path.replace(transparent_suffix, ".png")
                if os.path.exists(orig_path):
                    with Image.open(orig_path) as orig_img:
                        return orig_img.convert("L").point(lambda p: 255 if p > 127 else 0)
            
            return img.convert("L").point(lambda p: 255 if p > 127 else 0)

    @staticmethod
    def combine_masks(mask_paths: list[str], mode: str = "union") -> Image.Image:
        """
        Combines multiple binary masks into one.
        mode: "union" (OR) or "intersection" (AND)
        """
        if not mask_paths:
            return None
            
        base_mask = None
        for path in mask_paths:
            if not os.path.exists(path):
                continue
            
            img = MaskProcessor.load_binary_mask(path)
            arr = np.array(img)
            
            if base_mask is None:
                base_mask = arr
            elif mode == "union":
                base_mask = np.maximum(base_mask, arr)
            elif mode == "intersection":
                base_mask = np.minimum(base_mask, arr)
                    
        if base_mask is None:
            return None
            
        return Image.fromarray(base_mask)

    @staticmethod
    def subtract_mask(base_mask_path: str, subtract_mask_path: str) -> Image.Image:
        """
        Subtracts one mask from another (base & ~subtract).
        Used for protecting areas from being edited.
        """
        if not os.path.exists(base_mask_path):
            return None
        
        base = MaskProcessor.load_binary_mask(base_mask_path)
        base_arr = np.array(base)
        
        if not os.path.exists(subtract_mask_path):
            return base
            
        sub = MaskProcessor.load_binary_mask(subtract_mask_path)
        # Ensure sizes match
        if sub.size != base.size:
            sub = sub.resize(base.size)
        
        sub_arr = np.array(sub)
        
        # Result = base AND NOT subtract
        result_arr = np.where(sub_arr > 127, 0, base_arr)
        
        return Image.fromarray(result_arr)

    @staticmethod
    def save_mask(mask_img: Image.Image, directory: str, prefix: str = "mask") -> str:
        import uuid
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, f"{prefix}_{uuid.uuid4()}.png")
        mask_img.save(path)
        return path

    @staticmethod
    def expand_mask(mask_path: str, pixels: int = 5) -> Image.Image:
        """
        Expands the mask area using dilation. 
        Helps AI see more context around the object.
        """
        if not os.path.exists(mask_path):
            return None
        
        mask = MaskProcessor.load_binary_mask(mask_path)
        # Simple dilation using MaxFilter
        expanded = mask.filter(ImageFilter.MaxFilter(pixels * 2 + 1))
        return expanded

    @staticmethod
    def soften_mask(mask: Image.Image, radius: int = 5) -> Image.Image:
        """
        Applies Gaussian blur to the mask to create smooth transitions.
        Eliminates hard edges in inpainting.
        """
        if not mask:
            return None
        return mask.filter(ImageFilter.GaussianBlur(radius=radius))

    @staticmethod
    def get_mask_bounding_box(mask_path: str) -> tuple[int, int, int, int] | None:
        """
        Calculates the bounding box of the non-zero (white) pixels in the mask.
        Returns: (xmin, ymin, xmax, ymax) or None if mask is empty.
        """
        if not os.path.exists(mask_path):
            return None
        
        img = MaskProcessor.load_binary_mask(mask_path)
        arr = np.array(img)
        non_zero = np.nonzero(arr)
        if len(non_zero[0]) == 0 or len(non_zero[1]) == 0:
            return None
        ymin, xmin = int(np.min(non_zero[0])), int(np.min(non_zero[1]))
        ymax, xmax = int(np.max(non_zero[0])), int(np.max(non_zero[1]))
        
        if xmax - xmin <= 0 or ymax - ymin <= 0:
            return None
        return (xmin, ymin, xmax, ymax)

    @staticmethod
    def compute_crop_box(image_size: tuple[int, int], bbox: tuple[int, int, int, int], padding_ratio: float = 0.4) -> tuple[int, int, int, int]:
        """
        Computes a square crop box around the bbox with padding, constrained to image dimensions.
        image_size: (width, height)
        bbox: (xmin, ymin, xmax, ymax)
        """
        W, H = image_size
        xmin, ymin, xmax, ymax = bbox
        
        obj_w = xmax - xmin
        obj_h = ymax - ymin
        
        cx = xmin + obj_w / 2
        cy = ymin + obj_h / 2
        
        max_side = max(obj_w, obj_h) * (1.0 + padding_ratio * 2)
        crop_size = max(64, int(max_side))
        
        crop_size = min(crop_size, W, H)
        
        left = int(cx - crop_size / 2)
        top = int(cy - crop_size / 2)
        
        left = max(left, 0)
        top = max(top, 0)
            
        right = left + crop_size
        bottom = top + crop_size
        
        if right > W:
            diff = right - W
            left = max(0, left - diff)
            right = W
            
        if bottom > H:
            diff = bottom - H
            top = max(0, top - diff)
            bottom = H
            
        return (left, top, right, bottom)

    @staticmethod
    def apply_adaptive_feathering(mask_path: str) -> str:
        """
        Applies dilation and adaptive gaussian blur to a mask.
        Radius is calculated based on mask area:
        r = max(3, int(np.floor(np.sqrt(mask_area) * 0.02)))
        Returns the path to the updated mask.
        """
        if not os.path.exists(mask_path):
            return mask_path
            
        img = MaskProcessor.load_binary_mask(mask_path)
        arr = np.array(img)
        mask_area = int(np.sum(arr > 127))
        if mask_area == 0:
            return mask_path
            
        r = max(3, int(np.floor(np.sqrt(mask_area) * 0.02)))
        logger.info(f"[MaskProcessor] Calculated adaptive feathering radius: {r} for mask area: {mask_area}")
        
        dilated = img.filter(ImageFilter.MaxFilter(size=3))
        feathered = dilated.filter(ImageFilter.GaussianBlur(radius=r))
        feathered.save(mask_path)
        
        return mask_path

    @staticmethod
    def rle_decode(rle_str: str, shape: tuple[int, int]) -> np.ndarray:
        """
        Decodes a Run-Length Encoded string into a binary numpy array mask.
        Format: 'length1,value1,length2,value2,...' or space-separated.
        """
        if not rle_str:
            return np.zeros(shape, dtype=np.uint8)
            
        tokens = re.split(r'[\s,]+', rle_str.strip())
        if len(tokens) % 2 != 0:
            raise ValueError("Invalid RLE string length. Must be even pairs of length and value.")
            
        flat_mask = []
        for i in range(0, len(tokens), 2):
            length = int(tokens[i])
            value = int(tokens[i+1])
            flat_mask.extend([value] * length)
            
        arr = np.array(flat_mask, dtype=np.uint8)
        expected_size = shape[0] * shape[1]
        
        if arr.size != expected_size:
            logger.warning(
                f"[RLE Decoder] Size mismatch: decoded {arr.size} pixels, "
                f"expected {expected_size}. Resizing."
            )
            if arr.size > expected_size:
                arr = arr[:expected_size]
            else:
                arr = np.pad(arr, (0, expected_size - arr.size), 'constant')
                
        return arr.reshape(shape)

    @staticmethod
    def rle_encode(mask_arr: np.ndarray) -> str:
        """
        Encodes a binary numpy array mask into a Run-Length Encoded string.
        """
        flat = mask_arr.flatten()
        if flat.size == 0:
            return ""
            
        runs = []
        current_val = flat[0]
        run_len = 1
        
        for val in flat[1:]:
            if val == current_val:
                run_len += 1
            else:
                runs.append(f"{run_len},{current_val}")
                current_val = val
                run_len = 1
        runs.append(f"{run_len},{current_val}")
        return " ".join(runs)

    @staticmethod
    def expand_mask_bottom(mask_path: str, pixels: int) -> str:
        """
        Dilation helper that expands the mask area only downwards along the Y-axis.
        Used to capture the floor area for contact shadow generation.
        """
        if not os.path.exists(mask_path) or pixels <= 0:
            return mask_path
            
        img = MaskProcessor.load_binary_mask(mask_path)
        arr = np.array(img)
        height, width = arr.shape
        
        expanded = arr.copy()
        for shift in range(1, pixels + 1):
            shifted = np.zeros_like(arr)
            shifted[shift:, :] = arr[:-shift, :]
            expanded = np.maximum(expanded, shifted)
            
        Image.fromarray(expanded).save(mask_path)
        return mask_path

    @staticmethod
    def frequency_blend(
        img_bg: Image.Image,
        img_fg: Image.Image,
        mask: Image.Image,
        sigma: float = 2.0
    ) -> Image.Image:
        """
        Blends foreground and background using Laplacian frequency separation.
        """
        bg_np = np.array(img_bg.convert("RGB")).astype(float)
        fg_np = np.array(img_fg.convert("RGB")).astype(float)
        mask_np = np.array(mask.convert("L")).astype(float) / 255.0
        
        # Разложение на низкие частоты (размытие)
        bg_low = cv2.GaussianBlur(bg_np, (0, 0), sigma)
        fg_low = cv2.GaussianBlur(fg_np, (0, 0), sigma)
        
        # Разложение на высокие частоты (резкие детали)
        bg_high = bg_np - bg_low
        fg_high = fg_np - fg_low
        
        # Смешивание НЧ и ВЧ
        mask_low = cv2.GaussianBlur(mask_np, (0, 0), sigma * 1.5)
        low_blended = bg_low * (1 - mask_low[..., np.newaxis]) + fg_low * mask_low[..., np.newaxis]
        high_blended = bg_high * (1 - mask_np[..., np.newaxis]) + fg_high * mask_np[..., np.newaxis]
        
        result = np.clip(low_blended + high_blended, 0, 255).astype(np.uint8)
        return Image.fromarray(result)

    @staticmethod
    def unified_mask_builder(
        base_mask_path: str | None,
        brush_mask_rle: str | None,
        eraser_mask_rle: str | None,
        width: int,
        height: int,
        protected_mask_path: str | None = None,
        constraints_mask_path: str | None = None,
        task_metadata: dict | None = None,
    ) -> str:
        """
        Unified entry point for mask building.
        """
        if task_metadata is not None:
            task_metadata.setdefault("enforcement", {})["p0_mask_merge_used"] = True

        mask_arr = np.zeros((height, width), dtype=np.uint8)

        if base_mask_path and os.path.exists(base_mask_path):
            img = MaskProcessor.load_binary_mask(base_mask_path)
            mask_arr = np.array(img.resize((width, height), Image.Resampling.NEAREST))

        if brush_mask_rle:
            brush_arr = MaskProcessor.rle_decode(brush_mask_rle, (height, width))
            mask_arr = np.maximum(mask_arr, brush_arr)

        if eraser_mask_rle:
            eraser_arr = MaskProcessor.rle_decode(eraser_mask_rle, (height, width))
            mask_arr[eraser_arr > 0] = 0

        if protected_mask_path and os.path.exists(protected_mask_path):
            img = MaskProcessor.load_binary_mask(protected_mask_path)
            prot_arr = np.array(img.resize((width, height), Image.Resampling.NEAREST))
            mask_arr = np.clip(mask_arr.astype(float) - prot_arr.astype(float), 0, 255).astype(np.uint8)

        if constraints_mask_path and os.path.exists(constraints_mask_path):
            img = MaskProcessor.load_binary_mask(constraints_mask_path)
            const_arr = np.array(img.resize((width, height), Image.Resampling.NEAREST))
            mask_arr = np.clip(mask_arr.astype(float) - const_arr.astype(float), 0, 255).astype(np.uint8)

        if base_mask_path:
            out_path = base_mask_path
        else:
            import uuid
            mask_dir = os.path.join("data", "masks")
            os.makedirs(mask_dir, exist_ok=True)
            out_path = os.path.join(mask_dir, f"unified_{uuid.uuid4().hex[:8]}.png")

        Image.fromarray(mask_arr).save(out_path)
        return out_path

    @staticmethod
    def unified_blending_pipeline(
        img_bg: Image.Image,
        img_fg: Image.Image,
        mask: Image.Image,
        sigma: float = 3.0,
        task_metadata: dict | None = None,
    ) -> Image.Image:
        """
        Unified Laplacian Frequency-Separated Blending Pipeline.
        """
        if task_metadata is not None:
            task_metadata.setdefault("enforcement", {})["p0_frequency_blend_used"] = True

        return MaskProcessor.frequency_blend(img_bg, img_fg, mask, sigma=sigma)

    @staticmethod
    def unified_compositor(
        orig_img: Image.Image,
        gen_img: Image.Image,
        mask: Image.Image,
        object_mask: Image.Image | None = None,
        apply_shadow: bool = False,
        shadow_factor_val: float = 0.85,
        task_metadata: dict | None = None,
    ) -> Image.Image:
        """
        Unified image compositor incorporating contact shadows and frequency blending.
        """
        if task_metadata is not None:
            task_metadata.setdefault("enforcement", {})["p0_shadow_pass_executed"] = True

        bg_to_blend = orig_img.copy()
        w, h = orig_img.size

        if apply_shadow and object_mask:
            mask_resized = mask.resize((w, h), Image.Resampling.NEAREST).convert("L")
            obj_mask_resized = object_mask.resize((w, h), Image.Resampling.NEAREST).convert("L")

            mask_arr = np.array(mask_resized)
            obj_arr = np.array(obj_mask_resized)
            shadow_zone = np.logical_and(mask_arr > 127, obj_arr <= 127)

            if np.any(shadow_zone):
                bg_gray = cv2.cvtColor(np.array(orig_img), cv2.COLOR_RGB2GRAY)
                gen_resized_gray = gen_img.resize((w, h), Image.Resampling.BILINEAR)
                gen_gray = cv2.cvtColor(np.array(gen_resized_gray), cv2.COLOR_RGB2GRAY)
                shadow_diff = np.clip(bg_gray.astype(float) - gen_gray.astype(float), 0, 255)

                bg_arr = np.array(orig_img).astype(float)
                shadow_factor = 1.0 - (shadow_diff / 255.0) * shadow_factor_val
                bg_arr[shadow_zone] = (
                    bg_arr[shadow_zone] * shadow_factor[shadow_zone][..., np.newaxis]
                )
                bg_to_blend = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8))

        blend_mask = object_mask if (apply_shadow and object_mask) else mask
        gen_resized = gen_img.resize((w, h), Image.Resampling.BILINEAR)
        blend_mask_resized = blend_mask.resize((w, h), Image.Resampling.BILINEAR)

        result = MaskProcessor.unified_blending_pipeline(
            bg_to_blend,
            gen_resized,
            blend_mask_resized,
            sigma=2.0,
            task_metadata=task_metadata,
        )
        return result

