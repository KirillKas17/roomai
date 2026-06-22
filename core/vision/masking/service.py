
import numpy as np
from PIL import Image


class MaskService:
    @staticmethod
    def process_mask(mask_path: str, target_size: tuple = (512, 512)) -> str:
        """
        Cleans up and resizes a mask. 
        Ensures it is strictly black and white.
        """
        mask = Image.open(mask_path).convert("L")
        mask = mask.resize(target_size)
        
        # Thresholding to ensure binary mask
        mask_data = np.array(mask)
        mask_data = np.where(mask_data > 128, 255, 0).astype(np.uint8)
        
        processed_mask = Image.fromarray(mask_data)
        processed_path = mask_path.replace(".png", "_processed.png")
        processed_mask.save(processed_path)
        return processed_path

    @staticmethod
    def calculate_mask_area(mask_path: str) -> float:
        """Returns the percentage of the image covered by the mask."""
        mask = Image.open(mask_path).convert("L")
        mask_data = np.array(mask)
        return np.sum(mask_data > 0) / mask_data.size
