import uuid
import numpy as np
from typing import Any
from pydantic import BaseModel, Field
from core.logging.logger import get_logger

logger = get_logger()


class RegisteredObject(BaseModel):
    object_uuid: str = Field(default_factory=lambda: str(uuid.uuid4()))
    label: str
    bbox: list[float]  # [x1, y1, x2, y2]
    centroid: list[float]  # [cx, cy]
    clip_embedding: list[float] | None = None
    parent_version: str | None = None
    generation_epoch: int = 0
    parent_object_uuid: str | None = None
    origin_generation_id: str | None = None
    last_confirmed_revision: int | None = None


class SceneObjectRegistry:
    """Реестр стабильных Object IDs на основе гибридного сопоставления."""

    def __init__(self):
        self.weights = {
            "iou": 0.4,
            "centroid": 0.3,
            "class": 0.2,
            "embed": 0.1
        }

    def _calculate_iou(self, bbox1: list[float], bbox2: list[float]) -> float:
        x1 = max(bbox1[0], bbox2[0])
        y1 = max(bbox1[1], bbox2[1])
        x2 = min(bbox1[2], bbox2[2])
        y2 = min(bbox1[3], bbox2[3])

        intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area1 = (bbox1[2] - bbox1[0]) * (bbox1[3] - bbox1[1])
        area2 = (bbox2[2] - bbox2[0]) * (bbox2[3] - bbox2[1])
        union = area1 + area2 - intersection

        if union <= 0:
            return 0.0
        return intersection / union

    def _calculate_centroid_distance(self, c1: list[float], c2: list[float]) -> float:
        dist = np.sqrt((c1[0] - c2[0])**2 + (c1[1] - c2[1])**2)
        # Нормализуем расстояние от 0 до 1 (0 - идеальное совпадение, 1 - максимальное удаление)
        return float(np.clip(1.0 - dist, 0.0, 1.0))

    def _calculate_cosine_similarity(self, e1: list[float] | None, e2: list[float] | None) -> float:
        if not e1 or not e2:
            return 1.0  # Дефолтное совпадение при отсутствии эмбеддингов
        v1, v2 = np.array(e1), np.array(e2)
        norm_v1 = np.linalg.norm(v1)
        norm_v2 = np.linalg.norm(v2)
        if norm_v1 == 0 or norm_v2 == 0:
            return 0.0
        return float(np.dot(v1, v2) / (norm_v1 * norm_v2))

    def match_objects(
        self,
        detected_objects: list[dict[str, Any]],
        existing_registry: list[dict[str, Any]],
        parent_version_id: str | None = None,
        current_epoch: int = 0
    ) -> list[RegisteredObject]:
        """Сопоставляет новые детекции со старыми стабильными объектами."""
        matched_results: list[RegisteredObject] = []
        unmatched_existing = [RegisteredObject(**obj) for obj in existing_registry]

        for det in detected_objects:
            det_label = det["label"].lower()
            det_bbox = det["bbox"]
            det_centroid = [(det_bbox[0] + det_bbox[2]) / 2, (det_bbox[1] + det_bbox[3]) / 2]
            det_embed = det.get("clip_embedding")

            best_score = -1.0
            best_match: RegisteredObject | None = None

            for ext in unmatched_existing:
                iou = self._calculate_iou(det_bbox, ext.bbox)
                centroid_sim = self._calculate_centroid_distance(det_centroid, ext.centroid)
                class_match = 1.0 if det_label == ext.label.lower() else 0.0
                embed_sim = self._calculate_cosine_similarity(det_embed, ext.clip_embedding)

                # Гибридная оценка сходства
                score = (
                    self.weights["iou"] * iou +
                    self.weights["centroid"] * centroid_sim +
                    self.weights["class"] * class_match +
                    self.weights["embed"] * embed_sim
                )

                if score > best_score and score > 0.45:  # Порог уверенности сопоставления
                    best_score = score
                    best_match = ext

            if best_match:
                # Обновляем координаты существующего объекта, сохраняя стабильный UUID
                if not best_match.parent_object_uuid:
                    best_match.parent_object_uuid = best_match.object_uuid
                
                best_match.bbox = det_bbox
                best_match.centroid = det_centroid
                best_match.generation_epoch = current_epoch
                best_match.last_confirmed_revision = current_epoch
                
                matched_results.append(best_match)
                unmatched_existing.remove(best_match)
                logger.info(
                    f"Matched object: UUID={best_match.object_uuid}, Label={best_match.label} "
                    f"(score={best_score:.3f})"
                )
            else:
                # Создаем новый зарегистрированный объект
                new_obj = RegisteredObject(
                    label=det_label,
                    bbox=det_bbox,
                    centroid=det_centroid,
                    clip_embedding=det_embed,
                    parent_version=parent_version_id,
                    generation_epoch=current_epoch,
                    parent_object_uuid=None,
                    origin_generation_id=str(uuid.uuid4()),
                    last_confirmed_revision=current_epoch
                )
                matched_results.append(new_obj)
                logger.info(
                    f"Registered new object: UUID={new_obj.object_uuid}, Label={new_obj.label}"
                )

        return matched_results
