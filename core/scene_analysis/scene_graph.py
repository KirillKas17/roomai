import uuid
import time
from typing import Any, Optional
from pydantic import BaseModel, Field

from core.generation.runtime_cache import RuntimeCache
from core.logging.logger import get_logger
from core.scene_analysis.scene_inference import build_scene_insights
from providers.vision.object_detection.yolo_provider import YOLOProvider
from providers.vision.style_provider import StyleProvider
from providers.vision.segmentation_provider import SemanticSegmentationProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.gemini_vision_provider import GeminiVisionProvider

logger = get_logger()


class SceneObject(BaseModel):
    object_id: str | None = None
    label: str
    confidence: float
    bbox: list[float]
    mask_path: str | None = None
    svg_path: str | None = None
    is_editable: bool = True
    parent_object_uuid: str | None = None
    origin_generation_id: str | None = None
    last_confirmed_revision: int | None = None
    spatial_anchor: Optional[Any] = None


class MaterialProfile(BaseModel):
    dominant_material: str = "unknown"
    roughness: float = 0.5
    metalness: float = 0.0
    color_hex: str = "#ffffff"
    color_rgb: list[int] = Field(default_factory=lambda: [255, 255, 255])
    specular: float = 0.5


class LightingProfile(BaseModel):
    light_source_direction: list[float] = [0.0, 1.0, 0.0]
    ambient_intensity: float = 1.0
    shadow_softness: float = 0.5
    relight_mask_url: str | None = None


class ProvenanceInfo(BaseModel):
    origin_generation_id: str
    parent_object_uuid: str | None = None
    last_confirmed_revision: int = 1
    creation_timestamp: float = Field(default_factory=time.time)
    edit_operations_history: list[str] = Field(default_factory=list)


class SceneNode(SceneObject):
    node_uuid: str = Field(default_factory=lambda: str(uuid.uuid4()))
    parent_node_uuid: str | None = None
    material: MaterialProfile = Field(default_factory=MaterialProfile)
    lighting: LightingProfile = Field(default_factory=LightingProfile)
    provenance: ProvenanceInfo | None = None
    dependency_uuids: list[str] = Field(default_factory=list)


class SceneRuntimeGraph(BaseModel):
    graph_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    revision_id: int = 1
    state_hash: str = ""
    nodes: list[SceneNode] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def calculate_state_hash(self) -> str:
        import hashlib
        import json
        data = {
            "session_id": self.session_id,
            "revision_id": self.revision_id,
            "nodes": [node.model_dump(mode="json") for node in sorted(self.nodes, key=lambda n: n.node_uuid)],
            "metadata": self.metadata
        }
        serialized = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()



class SceneGraph(BaseModel):
    room_type: str = "unknown"
    dominant_style: str = "unknown"
    lighting: str = "unknown"
    scene_type: str = "interior"
    occupancy_type: str = "residential"
    finish_state: str = "empty_finished_room"
    conservative_mode: bool = False
    objects: list[SceneObject] = []
    editable_objects: list[str] = []
    protected_regions: list[str] = []
    geometry_constraints: dict[str, Any] = {}
    metadata: dict[str, Any] = {}


class SceneGraphBuilder:
    def __init__(self):
        from providers.vision.object_detection.yolo_provider import YOLOProvider
        from providers.vision.style_provider import StyleProvider
        from providers.vision.segmentation_provider import SemanticSegmentationProvider
        from providers.vision.sam_provider import SAMProvider
        from providers.vision.florence_provider import FlorenceProvider
        from providers.vision.gemini_vision_provider import GeminiVisionProvider

        self.yolo = YOLOProvider.get_instance()
        self.style = StyleProvider()
        self.cache = RuntimeCache.get_instance()
        self.semantic = SemanticSegmentationProvider()
        self.sam = SAMProvider()
        self.florence = FlorenceProvider.get_instance()
        self.gemini = GeminiVisionProvider()

    async def build(self, image_path: str, parent_version_id: Any | None = None) -> SceneGraph:
        # 1. Попытка восстановить состояние из родительской версии
        if parent_version_id:
            try:
                from core.database.session import AsyncSessionLocal
                from core.database.version_repository import VersionRepository
                async with AsyncSessionLocal() as session:
                    repo = VersionRepository(session)
                    parent_ver = await repo.get(str(parent_version_id))
                    if parent_ver and parent_ver.scene_state:
                        return SceneGraph(**parent_ver.scene_state)
            except Exception as e:
                logger.error(f"Failed to load parent scene state: {e}")

        # 2. Попытка прочитать из runtime кэша
        cached_graph = self.cache.get_inference(image_path, "scene_graph")
        if cached_graph:
            return SceneGraph(**cached_graph)

        logger.info(f"Building premium scene graph using Gemini + SAM2 for {image_path}")

        # 3. Детекция объектов через Gemini (Облачная VLM для архитектурного понимания)
        # Gemini лучше понимает перекрытия (occlusions) и структурные стены.
        try:
            detected_objects_raw = await self.gemini.detect_objects(image_path)
            if not detected_objects_raw:
                raise ValueError("Gemini returned no detections")
            logger.info(f"[SceneGraph] Gemini detected {len(detected_objects_raw)} objects.")
        except Exception as e:
            logger.warning(f"Gemini detection failed, falling back to Florence/YOLO: {e}")
            try:
                detected_objects_raw = await self.florence.detect_objects(image_path)
            except Exception as e2:
                logger.error(f"Florence-2 detection failed: {e2}")
                detected_objects_raw = await self.yolo.detect(image_path)

        # 4. Высокоточная сегментация SAM2 для каждого объекта
        sam_tasks = []
        for obj in detected_objects_raw:
            sam_tasks.append(self.sam.click_segmentation(image_path, box=obj["bbox"]))

        import asyncio
        sam_masks = await asyncio.gather(*sam_tasks, return_exceptions=True)

        from core.vision.contours import extract_smooth_svg_path

        objects = []
        for i, obj in enumerate(detected_objects_raw):
            label = obj["label"]
            mask_path = sam_masks[i] if not isinstance(sam_masks[i], Exception) else None
            svg_path = extract_smooth_svg_path(mask_path) if mask_path else None

            if not svg_path:
                b = obj["bbox"]
                svg_path = f"M {b[0]} {b[1]} L {b[2]} {b[1]} L {b[2]} {b[3]} L {b[0]} {b[3]} Z"

            objects.append(SceneObject(
                object_id=f"{label}_{len(objects)+1}",
                label=label,
                confidence=obj["confidence"],
                bbox=obj["bbox"],
                mask_path=mask_path,
                svg_path=svg_path,
                is_editable=True
            ))

        # 5. Дополнительно: семантические поверхности через SegFormer
        try:
            semantic_data = await self.semantic.detect_all_semantic_objects(
                image_path, target_types=["wall", "floor", "ceiling"]
            )
            for category, data in semantic_data.items():
                if any(obj.label == category for obj in objects): continue

                svg_path = extract_smooth_svg_path(data["mask_path"]) if data.get("mask_path") else None
                objects.append(SceneObject(
                    object_id=f"{category}_1",
                    label=category,
                    confidence=data["confidence"],
                    bbox=data["bbox"],
                    mask_path=data.get("mask_path"),
                    svg_path=svg_path,
                    is_editable=True
                ))
        except Exception as e:
            logger.warning(f"SegFormer additional analysis failed: {e}")

        # 6. Анализ стиля и классификация сцены
        # Использование Gemini для глубокого визуального анализа, если доступно
        try:
            gemini_analysis = await self.gemini.analyze_image(image_path)
            if "error" not in gemini_analysis:
                logger.info(f"[SceneGraph] Gemini deep analysis: {gemini_analysis.get('current_style')}")
                style_data = {"style": gemini_analysis.get("current_style")}
                # Merge suggestions or materials if needed into metadata
                graph_metadata = {
                    "gemini_materials": gemini_analysis.get("materials"),
                    "gemini_suggestions": gemini_analysis.get("suggestions")
                }
            else:
                style_data = await self.style.analyze_image(
                    image_path, detected_objects=[obj.model_dump() for obj in objects]
                )
                graph_metadata = {}
        except Exception:
            style_data = await self.style.analyze_image(
                image_path, detected_objects=[obj.model_dump() for obj in objects]
            )
            graph_metadata = {}

        from core.providers.registry import ProviderRegistry, ProviderType
        classifier = ProviderRegistry.get_instance().get(ProviderType.VISION, "classifier")
        classification = await classifier.classify_scene(image_path)

        insights = build_scene_insights(image_path, [obj.model_dump() for obj in objects])

        # Фильтруем дубликаты и пустые названия для списка рекомендаций
        editable_labels = list(set([obj.label for obj in objects if obj.confidence > 0.4]))

        graph = SceneGraph(
            room_type=classification["room_type"],
            dominant_style=style_data.get("style", insights["style"]),
            lighting=insights["lighting"],
            scene_type=classification["scene_type"],
            occupancy_type=classification.get("occupancy_type", "residential"),
            finish_state=classification["finish_state"],
            objects=objects,
            editable_objects=editable_labels,
            metadata={
                "dominant_colors": insights["dominant_colors"],
                "dominant_colors_rgb": insights.get("dominant_colors_rgb", []),
                "image_stats": insights["image_stats"],
                "finish_score": classification.get("finish_score", 1.0),
                "classification_method": classification["method"],
                **graph_metadata
            },
        )

        self.cache.set_inference(image_path, "scene_graph", graph.model_dump())
        return graph
