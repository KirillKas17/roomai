import numpy as np
from typing import List, Dict, Optional, Tuple
from pydantic import BaseModel, Field
from core.router.scene_specification import SceneObject, SpatialAnchorV2, Vector3D

class ObjectTrackingMatch(BaseModel):
    """
    Результат сопоставления объектов между версиями сцены.
    """
    source_id: str
    target_id: str
    confidence: float
    match_type: str  # 'visual', 'spatial', 'semantic', 'exact_id'

class ObjectTrackingConfig(BaseModel):
    """
    Конфигурация весов для алгоритма сопоставления объектов.
    """
    type_match_weight: float = 0.3
    spatial_distance_weight: float = 0.3
    visual_similarity_weight: float = 0.3
    semantic_similarity_weight: float = 0.1
    min_confidence_threshold: float = 0.5
    spatial_max_distance_meters: float = 2.0  # Максимальное расстояние для спациального матчинга

class ObjectTrackingEngine:
    """
    Интеллектуальная система отслеживания и сопоставления объектов (Object Tracking V2).
    Позволяет сопоставлять объекты между кадрами/итерациями редактирования без жесткой привязки к UUID.
    Использует комбинацию визуальных эмбеддингов, 3D координат и семантических свойств.
    """
    
    def __init__(self, config: Optional[ObjectTrackingConfig] = None):
        self.config = config or ObjectTrackingConfig()

    def calculate_spatial_score(self, anchor_a: Optional[SpatialAnchorV2], anchor_b: Optional[SpatialAnchorV2]) -> float:
        """
        Вычисляет сходство на основе 3D положения объектов.
        Использует экспоненциальный спад в зависимости от Евклидова расстояния.
        """
        if not anchor_a or not anchor_b:
            return 0.0
            
        pos_a = anchor_a.position_3d
        pos_b = anchor_b.position_3d
        
        if not pos_a or not pos_b:
            # Если 3D позиция отсутствует, проверяем пересечение 2D bbox
            bbox_a = anchor_a.bbox_2d
            bbox_b = anchor_b.bbox_2d
            if bbox_a and bbox_b:
                # Простейшая метрика IoU для 2D bbox
                x_left = max(bbox_a.xmin, bbox_b.xmin)
                y_top = max(bbox_a.ymin, bbox_b.ymin)
                x_right = min(bbox_a.xmax, bbox_b.xmax)
                y_bottom = min(bbox_a.ymax, bbox_b.ymax)
                
                if x_right < x_left or y_bottom < y_top:
                    return 0.0
                    
                intersection_area = (x_right - x_left) * (y_bottom - y_top)
                area_a = (bbox_a.xmax - bbox_a.xmin) * (bbox_a.ymax - bbox_a.ymin)
                area_b = (bbox_b.xmax - bbox_b.xmin) * (bbox_b.ymax - bbox_b.ymin)
                union_area = area_a + area_b - intersection_area
                
                return float(intersection_area / union_area) if union_area > 0 else 0.0
            return 0.0
            
        # Евклидово расстояние в 3D пространстве
        dx = pos_a.x - pos_b.x
        dy = pos_a.y - pos_b.y
        dz = pos_a.z - pos_b.z
        distance = np.sqrt(dx**2 + dy**2 + dz**2)
        
        if distance > self.config.spatial_max_distance_meters:
            return 0.0
            
        # Экспоненциальный спад: расстояние 0м -> score 1.0; max_distance -> близко к 0
        return float(np.exp(-distance))

    def calculate_visual_score(self, embedding_a: Optional[List[float]], embedding_b: Optional[List[float]]) -> float:
        """
        Вычисляет косинусное сходство между визуальными эмбеддингами (например, DINOv2).
        """
        if not embedding_a or not embedding_b:
            return 0.0
            
        # Нормализация и скалярное произведение
        arr_a = np.array(embedding_a)
        arr_b = np.array(embedding_b)
        
        norm_a = np.linalg.norm(arr_a)
        norm_b = np.linalg.norm(arr_b)
        
        if norm_a == 0 or norm_b == 0:
            return 0.0
            
        cosine_sim = np.dot(arr_a, arr_b) / (norm_a * norm_b)
        # Приводим к диапазону [0, 1]
        return float((cosine_sim + 1.0) / 2.0)

    def calculate_semantic_score(self, obj_a: SceneObject, obj_b: SceneObject) -> float:
        """
        Сравнение семантики объектов (цвет, материалы).
        """
        score = 0.0
        attrs_checked = 0
        
        if obj_a.color and obj_b.color:
            attrs_checked += 1
            if obj_a.color.lower() == obj_b.color.lower():
                score += 1.0
                
        if obj_a.material and obj_b.material:
            attrs_checked += 1
            if obj_a.material.name.lower() == obj_b.material.name.lower():
                score += 1.0
            elif obj_a.material.finish and obj_b.material.finish and obj_a.material.finish.lower() == obj_b.material.finish.lower():
                score += 0.5
                
        return score / attrs_checked if attrs_checked > 0 else 0.5

    def match_objects(
        self,
        current_objects: List[SceneObject],
        detected_objects: List[SceneObject],
        current_embeddings: Optional[Dict[str, List[float]]] = None,
        detected_embeddings: Optional[Dict[str, List[float]]] = None
    ) -> List[ObjectTrackingMatch]:
        """
        Выполняет сопоставление объектов текущей сцены с вновь обнаруженными объектами.
        Возвращает список подтвержденных связей.
        """
        current_embeddings = current_embeddings or {}
        detected_embeddings = detected_embeddings or {}
        
        matches: List[ObjectTrackingMatch] = []
        
        # Строим матрицу сходства
        similarity_matrix = []
        for curr_idx, curr_obj in enumerate(current_objects):
            row = []
            for det_idx, det_obj in enumerate(detected_objects):
                # 0. Строгая проверка на тип объекта (если типы категорически не совпадают, снижаем вес)
                type_score = 1.0 if curr_obj.object_type == det_obj.object_type else 0.0
                
                # 1. Спациальный скор (3D или 2D координаты)
                spatial_score = self.calculate_spatial_score(curr_obj.spatial_anchor, det_obj.spatial_anchor)
                
                # 2. Визуальный скор (DINOv2 эмбеддинги)
                emb_a = current_embeddings.get(curr_obj.id)
                emb_b = detected_embeddings.get(det_obj.id)
                visual_score = self.calculate_visual_score(emb_a, emb_b)
                
                # 3. Семантический скор (цвета, материалы)
                semantic_score = self.calculate_semantic_score(curr_obj, det_obj)
                
                # Взвешенное суммирование
                total_score = (
                    type_score * self.config.type_match_weight +
                    spatial_score * self.config.spatial_distance_weight +
                    visual_score * self.config.visual_similarity_weight +
                    semantic_score * self.config.semantic_similarity_weight
                )
                
                # Если UUID идентичны (точное совпадение), даем приоритет
                if curr_obj.id == det_obj.id:
                    total_score = 1.0
                    
                row.append(total_score)
            similarity_matrix.append(row)
            
        # Жадный алгоритм сопоставления пар
        used_detected = set()
        
        # Сортируем все возможные пары по убыванию сходства
        pairs = []
        for c_idx in range(len(current_objects)):
            for d_idx in range(len(detected_objects)):
                pairs.append((similarity_matrix[c_idx][d_idx], c_idx, d_idx))
                
        pairs.sort(key=lambda x: x[0], reverse=True)
        
        for score, c_idx, d_idx in pairs:
            if d_idx in used_detected:
                continue
                
            curr_obj = current_objects[c_idx]
            det_obj = detected_objects[d_idx]
            
            # Если скор выше порога или это точное совпадение UUID
            if score >= self.config.min_confidence_threshold or curr_obj.id == det_obj.id:
                match_type = 'exact_id' if curr_obj.id == det_obj.id else 'visual'
                if score < 1.0:
                    # Уточняем преобладающий тип матчинга
                    spatial_score = self.calculate_spatial_score(curr_obj.spatial_anchor, det_obj.spatial_anchor)
                    visual_score = self.calculate_visual_score(current_embeddings.get(curr_obj.id), detected_embeddings.get(det_obj.id))
                    if spatial_score > visual_score:
                        match_type = 'spatial'
                    elif visual_score == 0 and spatial_score == 0:
                        match_type = 'semantic'
                        
                matches.append(ObjectTrackingMatch(
                    source_id=curr_obj.id,
                    target_id=det_obj.id,
                    confidence=score,
                    match_type=match_type
                ))
                used_detected.add(d_idx)
                
        return matches
