from PIL import Image


class ImageProcessor:
    @staticmethod
    def blend_mask(image_path: str, mask_path: str, output_path: str, opacity: float = 0.5):
        """Blends a mask over an image for preview purposes."""
        img = Image.open(image_path).convert("RGBA")
        mask = Image.open(mask_path).convert("L").resize(img.size)
        
        overlay = Image.new("RGBA", img.size, (255, 0, 0, int(255 * opacity)))
        preview = Image.composite(overlay, img, mask)
        preview.save(output_path)
        return output_path

    @staticmethod
    def normalize_image(image_path: str, target_size=(1024, 1024)):
        """Resizes and normalizes image for processing."""
        img = Image.open(image_path)
        img.thumbnail(target_size, Image.Resampling.LANCZOS)
        img.save(image_path)
        return image_path
