import os
import json
from typing import Any, Optional
from pydantic import BaseModel, Field

from core.logging.logger import get_logger
from core.config.loader import get_config

logger = get_logger()


class SceneObjectData(BaseModel):
    label: str
    bbox: list[float]  # [x1, y1, x2, y2] normalized or absolute
    confidence: float


class SceneGraphData(BaseModel):
    objects: list[SceneObjectData] = Field(default_factory=list)
    relations: list[str] = Field(default_factory=list)
    focal_points: list[str] = Field(default_factory=list)
    walking_paths: list[list[list[float]]] = Field(default_factory=list)  # list of paths, each path is list of [x, y]
    symmetry_axes: list[dict[str, Any]] = Field(default_factory=list)
    blocked_zones: list[list[float]] = Field(default_factory=list)  # list of bboxes [x1, y1, x2, y2]
    conversation_clusters: list[list[str]] = Field(default_factory=list)  # list of object labels grouping together


class SceneGraphEngine:
    def __init__(self):
        self.config = get_config()

    def _get_llm(self) -> Optional[Any]:
        from core.providers.registry import ProviderRegistry, ProviderType
        try:
            return ProviderRegistry.get_instance().get(ProviderType.LLM)
        except Exception as e:
            logger.debug(f"LLM Provider not registered: {e}")
            return None

    async def analyze_scene(
        self,
        image_path: str,
        objects_data: list[dict[str, Any]],
        depth_map_path: Optional[str] = None,
        seg_masks: Optional[dict[str, str]] = None,
        trace_id: Optional[str] = None
    ) -> SceneGraphData:
        """
        Builds a semantic and geometric Scene Graph.
        Uses fast deterministic geometric heuristics based on YOLO bboxes.
        """
        logger.info(f"[TRACE: {trace_id or 'N/A'}] Calculating geometric Scene Graph heuristics (VLM bypassed)...")
        return self._calculate_heuristics(objects_data)

    def _calculate_heuristics(self, objects_data: list[dict[str, Any]]) -> SceneGraphData:
        objs = []
        relations = []
        focal_points = []
        blocked_zones = []
        conversation_clusters = []
        
        # Парсим объекты
        for obj in objects_data:
            objs.append(SceneObjectData(
                label=obj.get("label", "unknown").lower(),
                bbox=obj.get("bbox", [0, 0, 0, 0]),
                confidence=obj.get("confidence", 0.0)
            ))

        labels = [o.label for o in objs]

        # 1. Выявление фокусных точек (ТВ, камины, кровати, крупные окна)
        for o in objs:
            if o.label in ("tv", "fireplace", "bed"):
                focal_points.append(o.label)
            elif o.label == "window":
                # Крупные окна — фокусная точка
                x1, y1, x2, y2 = o.bbox
                area = (x2 - x1) * (y2 - y1)
                if area > 0.15:  # Больше 15% площади изображения
                    focal_points.append("panoramic_window")

        if not focal_points:
            focal_points.append("room_center")

        # 2. Выявление пространственных отношений (Relations)
        # Ищем диван и ТВ
        sofas = [o for o in objs if o.label in ("sofa", "couch")]
        tvs = [o for o in objs if o.label == "tv"]
        for s in sofas:
            for t in tvs:
                # Если они находятся друг напротив друга
                s_cx = (s.bbox[0] + s.bbox[2]) / 2
                t_cx = (t.bbox[0] + t.bbox[2]) / 2
                if abs(s_cx - t_cx) < 0.3:  # Центры по горизонтали близки
                    relations.append(f"{s.label} faces tv")

        # Ищем обеденный стол и кухню
        tables = [o for o in objs if o.label in ("dining table", "table")]
        kitchen_signals = ("refrigerator", "sink", "microwave", "oven")
        kitchen_items = [o for o in objs if o.label in kitchen_signals]
        for tbl in tables:
            if kitchen_items:
                relations.append(f"{tbl.label} near kitchen zone")
            
            # Проверяем стулья вокруг стола
            chairs = [o for o in objs if o.label == "chair"]
            tbl_cx = (tbl.bbox[0] + tbl.bbox[2]) / 2
            tbl_cy = (tbl.bbox[1] + tbl.bbox[3]) / 2
            nearby_chairs = 0
            for ch in chairs:
                ch_cx = (ch.bbox[0] + ch.bbox[2]) / 2
                ch_cy = (ch.bbox[1] + ch.bbox[3]) / 2
                dist = ((tbl_cx - ch_cx)**2 + (tbl_cy - ch_cy)**2)**0.5
                if dist < 0.4:
                    nearby_chairs += 1
            if nearby_chairs >= 2:
                relations.append(f"chairs clustered around {tbl.label}")

        # Ищем кровать и окна
        beds = [o for o in objs if o.label == "bed"]
        windows = [o for o in objs if o.label == "window"]
        for bed in beds:
            for win in windows:
                bed_cy = (bed.bbox[1] + bed.bbox[3]) / 2
                win_cy = (win.bbox[1] + win.bbox[3]) / 2
                if abs(bed_cy - win_cy) < 0.2:
                    relations.append("bed aligned with windows")

        # 3. Вычисление осей симметрии
        # Если веса объектов слева и справа сбалансированы
        left_weight = 0
        right_weight = 0
        for o in objs:
            cx = (o.bbox[0] + o.bbox[2]) / 2
            if cx < 0.5:
                left_weight += 1
            else:
                right_weight += 1
        
        symmetry_axes = []
        if abs(left_weight - right_weight) <= 1 and len(objs) > 1:
            symmetry_axes.append({"axis": "vertical", "coordinate": 0.5, "type": "bilateral"})

        # 4. Блокируемые зоны (двери, окна, проходы)
        doors = [o for o in objs if o.label in ("door", "doorway")]
        for d in doors:
            # Зона перед дверью: расширяем bbox двери вниз на 0.2
            x1, y1, x2, y2 = d.bbox
            blocked_zones.append([x1, y2, x2, min(1.0, y2 + 0.25)])

        for w in windows:
            # Непосредственно перед окном
            x1, y1, x2, y2 = w.bbox
            blocked_zones.append([x1, y2 - 0.05, x2, min(1.0, y2 + 0.15)])

        # 5. Группы общения (Conversation Clusters)
        # Группируем диваны, кресла и столики
        conversational_items = [o for o in objs if o.label in ("sofa", "couch", "chair", "armchair", "coffee table")]
        if len(conversational_items) >= 2:
            cluster = [o.label for o in conversational_items]
            conversation_clusters.append(cluster)
            relations.append("conversational seating group established")

        # 6. Пути движения (Walking Paths)
        # Дефолтный путь от воображаемого входа (внизу 0.5, 1.0) к центру и к окнам/дверям
        walking_paths = []
        start_point = [0.5, 0.9]
        
        # Если есть двери, строим пути к ним
        if doors:
            for d in doors:
                d_cx = (d.bbox[0] + d.bbox[2]) / 2
                d_cy = (d.bbox[1] + d.bbox[3]) / 2
                walking_paths.append([start_point, [d_cx, d_cy]])
        else:
            # Просто путь через центр
            walking_paths.append([start_point, [0.5, 0.5]])

        return SceneGraphData(
            objects=objs,
            relations=relations,
            focal_points=focal_points,
            walking_paths=walking_paths,
            symmetry_axes=symmetry_axes,
            blocked_zones=blocked_zones,
            conversation_clusters=conversation_clusters
        )
