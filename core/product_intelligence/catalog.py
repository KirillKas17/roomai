import base64
import hashlib
import io
import os
from typing import Any

from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from core.database.repositories.product_repository import ProductRepository
from core.logging.logger import get_logger
from core.product_intelligence.interfaces import BaseAttributeExtractor, BaseCLIPProvider
from core.product_intelligence.visual_matching import average_embeddings, normalize_embedding

logger = get_logger()

def load_image(image_input: Any) -> Image.Image | None:
    if image_input is None:
        return None
    if isinstance(image_input, Image.Image):
        return image_input
    if isinstance(image_input, str):
        if image_input.startswith("data:image"):
            try:
                header, encoded = image_input.split(",", 1)
                data = base64.b64decode(encoded)
                return Image.open(io.BytesIO(data))
            except Exception as e:
                logger.error(f"Failed to parse base64 image: {e}")
                return None
        elif os.path.exists(image_input):
            try:
                return Image.open(image_input)
            except Exception as e:
                logger.error(f"Failed to open image path {image_input}: {e}")
                return None
        elif image_input.startswith("http://") or image_input.startswith("https://"):
            try:
                import httpx
                with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                    response = client.get(image_input)
                    response.raise_for_status()
                return Image.open(io.BytesIO(response.content))
            except Exception as e:
                logger.error(f"Failed to download image from URL {image_input}: {e}")
                return None
        else:
            logger.warning(f"Image path does not exist and is not a valid URL: {image_input}")
            return None
    if isinstance(image_input, bytes):
        try:
            return Image.open(io.BytesIO(image_input))
        except Exception as e:
            logger.error(f"Failed to load image from bytes: {e}")
            return None
    logger.warning(f"Unsupported image type: {type(image_input)}")
    return None

def normalize_attribute(name: str, value: str | None) -> str | None:
    if not value:
        return None
    val = value.strip().lower()

    if name == "color":
        # beige ≈ light beige ≈ sand
        if val in ["beige", "light beige", "sand", "cream", "ivory", "wheat"]:
            return "beige"
        if val in ["white", "snow", "off-white"]:
            return "white"
        if val in ["black", "charcoal", "dark grey", "onyx"]:
            return "black"
        if val in ["grey", "gray", "silver"]:
            return "grey"
        if val in ["brown", "chocolate", "espresso", "taupe"]:
            return "brown"

    elif name == "material":
        # fabric ≈ textile ≈ soft upholstery
        if val in ["fabric", "textile", "soft upholstery", "boucle", "velvet", "chenille", "linen", "cotton", "polyester"]:
            return "fabric"
        if val in ["wood", "wooden", "oak", "walnut", "pine", "timber"]:
            return "wood"
        if val in ["metal", "steel", "iron", "aluminum", "brass", "chrome", "bronze"]:
            return "metal"
        if val in ["leather", "faux leather", "eco-leather", "suede"]:
            return "leather"
        if val in ["glass", "tempered glass"]:
            return "glass"

    return val

class MockCLIPProvider(BaseCLIPProvider):
    """
    Deterministic Mock CLIP Provider that runs offline, generating consistent pseudo-embeddings
    based on image content (color histograms/hashes) and text hashes.
    """
    async def load(self) -> None:
        pass
    async def unload(self) -> None:
        pass
    async def encode_image(self, image_input: Any) -> list[float]:
        img = load_image(image_input)
        vector = [0.0] * 512
        if img:
            # Simple feature: average RGB values and resize histogram
            img_resized = img.convert("RGB").resize((8, 8))
            pixels = list(img_resized.getdata())
            # Fill vector with pixel values normalized to -1..1
            for i, pixel in enumerate(pixels[:100]):
                if i * 3 + 2 < 512:
                    vector[i * 3] = (pixel[0] / 127.5) - 1.0
                    vector[i * 3 + 1] = (pixel[1] / 127.5) - 1.0
                    vector[i * 3 + 2] = (pixel[2] / 127.5) - 1.0
        else:
            # Fallback to random/hash seed
            h = hashlib.sha256(str(image_input).encode()).hexdigest()
            for i in range(512):
                val = int(h[i % len(h)], 16) / 15.0
                vector[i] = val * 2.0 - 1.0

        # Normalize vector
        norm = sum(x*x for x in vector) ** 0.5
        if norm > 0:
            vector = [x / norm for x in vector]
        return vector

    async def encode_text(self, text: str) -> list[float]:
        # Hash based representation
        vector = [0.0] * 512
        cleaned = text.strip().lower()
        h = hashlib.sha256(cleaned.encode()).hexdigest()
        for i in range(512):
            val = int(h[i % len(h)], 16) / 15.0
            vector[i] = val * 2.0 - 1.0

        # Add basic keyword associations to vectors to support simple text-visual alignment
        keywords = {
            "sofa": 0, "couch": 0,
            "chair": 1, "armchair": 1,
            "table": 2, "desk": 2,
            "lamp": 3, "lighting": 3,
            "beige": 4, "sand": 4,
            "wood": 5, "metal": 6
        }
        for kw, idx in keywords.items():
            if kw in cleaned:
                vector[idx % 512] += 1.0
                vector[(idx + 13) % 512] -= 1.0

        # Normalize vector
        norm = sum(x*x for x in vector) ** 0.5
        if norm > 0:
            vector = [x / norm for x in vector]
        return vector

class HFCLIPProvider(BaseCLIPProvider):
    """
    Production CLIP Provider using Hugging Face transformers.
    """
    def __init__(self):
        self.model = None
        self.processor = None
        self.mock = MockCLIPProvider()
        self.is_loaded = False

    async def load(self) -> None:
        if self.is_loaded:
            return
        try:
            from transformers import CLIPModel, CLIPProcessor
            logger.info("Loading CLIP model on CPU (Optimization for Affiliate System)...")
            self.processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
            self.model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")

            # FORCE CPU: We don't need GPU for small-batch affiliate embeddings
            self.model = self.model.to("cpu")
            self.is_loaded = True
        except Exception as e:
            logger.error(f"Failed to load CLIP on CPU: {e}")
            self.is_loaded = False

    async def unload(self) -> None:
        if not self.is_loaded:
            return
        self.model = None
        self.processor = None
        self.is_loaded = False
        import gc

        import torch
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        logger.info("HuggingFace CLIP model unloaded.")

    async def encode_image(self, image_input: Any) -> list[float]:
        if not self.is_loaded:
            await self.load()
        if not self.is_loaded or self.model is None or self.processor is None:
            return await self.mock.encode_image(image_input)

        img = load_image(image_input)
        if img is None:
            return await self.mock.encode_image(image_input)

        try:
            import torch
            inputs = self.processor(images=img, return_tensors="pt")
            device = next(self.model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            with torch.no_grad():
                image_features = self.model.get_image_features(**inputs)
            features = image_features[0].cpu().numpy().tolist()
            # Normalize
            norm = sum(x*x for x in features) ** 0.5
            if norm > 0:
                features = [x / norm for x in features]
            return features
        except Exception as e:
            logger.error(f"Error encoding image with CLIP: {e}")
            return await self.mock.encode_image(image_input)

    async def encode_text(self, text: str) -> list[float]:
        if not self.is_loaded:
            await self.load()
        if not self.is_loaded or self.model is None or self.processor is None:
            return await self.mock.encode_text(text)

        try:
            import torch
            inputs = self.processor(text=[text], return_tensors="pt", padding=True)
            device = next(self.model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            with torch.no_grad():
                text_features = self.model.get_text_features(**inputs)
            features = text_features[0].cpu().numpy().tolist()
            # Normalize
            norm = sum(x*x for x in features) ** 0.5
            if norm > 0:
                features = [x / norm for x in features]
            return features
        except Exception as e:
            logger.error(f"Error encoding text with CLIP: {e}")
            return await self.mock.encode_text(text)

class MockAttributeExtractor(BaseAttributeExtractor):
    """
    Rule-based mock extractor using title regexes and metadata heuristics.
    """
    async def extract_attributes(self, image_input: Any, title: str | None = None) -> dict[str, Any]:
        attrs = {
            "type": "unknown",
            "color": "unknown",
            "material": "unknown",
            "style_hint": "unknown"
        }
        title_str = title.lower() if title else ""

        # Type
        if "диван" in title_str or "sofa" in title_str or "couch" in title_str:
            attrs["type"] = "sofa"
        elif "стул" in title_str or "кресло" in title_str or "chair" in title_str or "armchair" in title_str:
            attrs["type"] = "chair"
        elif "стол" in title_str or "table" in title_str or "desk" in title_str:
            attrs["type"] = "table"
        elif "лампа" in title_str or "светильник" in title_str or "lamp" in title_str or "light" in title_str:
            attrs["type"] = "lamp"

        # Color
        colors = ["beige", "white", "black", "grey", "brown", "red", "blue", "green", "yellow", "orange", "pink", "purple"]
        russian_colors = {
            "бежев": "beige", "бел": "white", "черн": "black", "сер": "grey", "коричн": "brown",
            "красн": "red", "син": "blue", "голуб": "blue", "зелен": "green", "желт": "yellow"
        }
        for kw, col in russian_colors.items():
            if kw in title_str:
                attrs["color"] = col
                break
        if attrs["color"] == "unknown":
            for col in colors:
                if col in title_str:
                    attrs["color"] = col
                    break

        # Material
        materials = ["fabric", "wood", "metal", "leather", "glass"]
        russian_materials = {
            "тканев": "fabric", "текстил": "fabric", "велюр": "fabric", "букле": "fabric", "рогожк": "fabric",
            "дерев": "wood", "дуб": "wood", "орех": "wood", "сосн": "wood",
            "метал": "metal", "сталь": "metal", "желез": "metal",
            "кожан": "leather", "экокож": "leather",
            "стекл": "glass"
        }
        for kw, mat in russian_materials.items():
            if kw in title_str:
                attrs["material"] = mat
                break
        if attrs["material"] == "unknown":
            for mat in materials:
                if mat in title_str:
                    attrs["material"] = mat
                    break

        # Style
        styles = ["modern", "scandinavian", "minimalist", "classic", "industrial", "loft"]
        russian_styles = {
            "современ": "modern", "сканди": "scandinavian", "минимал": "minimalist",
            "классич": "classic", "лофт": "industrial", "индустр": "industrial"
        }
        for kw, stl in russian_styles.items():
            if kw in title_str:
                attrs["style_hint"] = stl
                break
        if attrs["style_hint"] == "unknown":
            for stl in styles:
                if stl in title_str:
                    attrs["style_hint"] = stl
                    break

        return attrs

class VisionAttributeExtractor(BaseAttributeExtractor):
    """
    Combined production extractor that uses CLIP-based zero-shot classification
    on the image and falls back to rule-based title extraction.
    """
    def __init__(self, clip_provider: BaseCLIPProvider):
        self.clip = clip_provider
        self.mock = MockAttributeExtractor()

    async def extract_attributes(self, image_input: Any, title: str | None = None) -> dict[str, Any]:
        # Extract base attributes from title first
        title_attrs = await self.mock.extract_attributes(image_input, title)

        # If no image is provided, or we are using mock CLIP, just return title attributes
        if image_input is None or isinstance(self.clip, MockCLIPProvider):
            return title_attrs

        img = load_image(image_input)
        if img is None:
            return title_attrs

        try:
            # We will use zero-shot visual classification with CLIP
            # Let's define the label sets
            labels = {
                "color": ["beige", "white", "black", "grey", "brown", "red", "blue", "green"],
                "material": ["fabric upholstery", "wood", "metal", "leather", "glass"],
                "style_hint": ["modern design", "scandinavian style", "minimalist design", "classic style", "industrial loft style"]
            }

            # Encode image
            image_emb = await self.clip.encode_image(img)
            import numpy as np
            img_vector = np.array(image_emb)

            extracted = {}
            for attr_name, candidates in labels.items():
                best_candidate = None
                best_score = -1.0

                for candidate in candidates:
                    text_emb = await self.clip.encode_text(f"a photo of a furniture with {candidate}")
                    text_vector = np.array(text_emb)
                    score = float(np.dot(img_vector, text_vector))
                    if score > best_score:
                        best_score = score
                        best_candidate = candidate.split()[0] # get first word e.g. "fabric" from "fabric upholstery"

                extracted[attr_name] = best_candidate

            # Merge: prefer CLIP for color/material if it has high confidence, else fall back to title
            result = {}
            result["type"] = title_attrs["type"]
            result["color"] = normalize_attribute("color", extracted.get("color") or title_attrs["color"])
            result["material"] = normalize_attribute("material", extracted.get("material") or title_attrs["material"])
            result["style_hint"] = extracted.get("style_hint") or title_attrs["style_hint"]

            return result
        except Exception as e:
            logger.error(f"Error in VisionAttributeExtractor zero-shot: {e}")
            return title_attrs

async def ingest_catalog_item(
    item_data: dict[str, Any],
    session: AsyncSession,
    clip_provider: BaseCLIPProvider,
    attr_extractor: BaseAttributeExtractor
) -> dict[str, Any]:
    """
    Process catalog item: encode image, extract attributes, and store in database.
    """
    logger.info(f"Ingesting catalog item: {item_data.get('product_id')}")

    # 1. CLIP encoding: main image + optional gallery average pooling
    image = item_data.get("image")
    gallery_images = item_data.get("images") or []
    image_inputs = []
    if image:
        image_inputs.append(image)
    image_inputs.extend([img for img in gallery_images if img and img != image])

    embedding = []
    clip_source = item_data.get("clip_source", "clip_vit_b32")
    if image_inputs:
        image_embeddings = []
        for img_input in image_inputs:
            encoded = await clip_provider.encode_image(img_input)
            if encoded:
                image_embeddings.append(encoded)
        embedding = average_embeddings(image_embeddings)
    if not embedding:
        # Fallback to title text embedding for cold-start catalog rows without usable images.
        embedding = await clip_provider.encode_text(item_data["title"])
    embedding = normalize_embedding(embedding)

    # 2. Extract attributes
    raw_attributes = item_data.get("attributes", {})
    extracted = await attr_extractor.extract_attributes(image, item_data["title"])

    # Merge, prioritizing passed attributes
    attributes = {
        "color": normalize_attribute("color", raw_attributes.get("color") or extracted.get("color")),
        "material": normalize_attribute("material", raw_attributes.get("material") or extracted.get("material")),
        "style": raw_attributes.get("style") or extracted.get("style_hint"),
        "shape": raw_attributes.get("shape") or extracted.get("shape", {}),
        "dimensions": raw_attributes.get("dimensions") or extracted.get("dimensions", {}),
        "clip": {
            "source": clip_source,
            "embedding_dimension": len(embedding),
            "normalized": True,
            "gallery_count": len(image_inputs)
        }
    }

    # 3. Store
    repo = ProductRepository(session)
    db_item = await repo.upsert_catalog_item({
        "product_id": item_data["product_id"],
        "title": item_data["title"],
        "category": item_data["category"],
        "image": image if isinstance(image, str) else None, # only store string path/url
        "price": item_data["price"],
        "attributes": attributes,
        "embedding": embedding,
        "source": item_data["source"]
    })

    return {
        "product_id": db_item.product_id,
        "title": db_item.title,
        "category": db_item.category,
        "image": db_item.image,
        "price": db_item.price,
        "attributes": db_item.attributes,
        "embedding_length": len(db_item.embedding),
        "source": db_item.source
    }
