from typing import Any
from pydantic import BaseModel, Field
from core.scene_analysis.scene_graph_engine import SceneGraphData

class LayoutValidationResult(BaseModel):
    is_valid: bool
    score: float  # 0.0 to 1.0 (1.0 is perfect layout, <0.7 is bad)
    issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class LayoutReasoner:
    """
    Evaluates layout ergonomics and furniture balance based on Scene Graph spatial representation.
    """

    def validate_layout(self, graph: SceneGraphData) -> LayoutValidationResult:
        issues = []
        recommendations = []
        deductions = 0.0

        # 1. Проверяем блокировку дверей и окон (Doorway & Window Clearance)
        for zone in graph.blocked_zones:
            zx1, zy1, zx2, zy2 = zone
            for obj in graph.objects:
                if obj.label in ("door", "window", "doorway", "panoramic_window"):
                    continue
                
                # Проверяем пересечение bounding box мебели с заблокированной зоной
                ox1, oy1, ox2, oy2 = obj.bbox
                
                # Вычисляем пересечение
                ix1 = max(zx1, ox1)
                iy1 = max(zy1, oy1)
                ix2 = min(zx2, ox2)
                iy2 = min(zy2, oy2)
                
                if ix1 < ix2 and iy1 < iy2:
                    overlap_area = (ix2 - ix1) * (iy2 - iy1)
                    if overlap_area > 0.01:  # Значимое перекрытие
                        issues.append(f"Furniture ({obj.label}) blocks architectural clearance zones (door/window path)")
                        recommendations.append(f"Move the {obj.label} away from doors and window pathways to keep circulation open.")
                        deductions += 0.2
                        break

        # 2. Проверяем ТВ и диван (TV-to-Sofa distance & alignment)
        sofas = [o for o in graph.objects if o.label in ("sofa", "couch")]
        tvs = [o for o in graph.objects if o.label == "tv"]
        
        if tvs and sofas:
            aligned = False
            for s in sofas:
                s_cx = (s.bbox[0] + s.bbox[2]) / 2
                s_cy = (s.bbox[1] + s.bbox[3]) / 2
                
                for t in tvs:
                    t_cx = (t.bbox[0] + t.bbox[2]) / 2
                    t_cy = (t.bbox[1] + t.bbox[3]) / 2
                    
                    # Проверяем расстояние по вертикали (или горизонтали)
                    dist = ((s_cx - t_cx)**2 + (s_cy - t_cy)**2)**0.5
                    
                    # Идеальное расстояние от 0.3 до 0.7
                    if dist < 0.25:
                        issues.append("Sofa is too close to the TV")
                        recommendations.append("Increase distance between TV and seating group for better eye comfort.")
                        deductions += 0.1
                    elif dist > 0.8:
                        issues.append("Sofa is too far from the TV")
                        recommendations.append("Bring TV and sofas closer to establish a cohesive media zone.")
                        deductions += 0.05
                    
                    if abs(s_cx - t_cx) < 0.25:
                        aligned = True
            
            if not aligned:
                issues.append("TV and main sofa are misaligned")
                recommendations.append("Align the TV directly opposite the primary seating area.")
                deductions += 0.15

        # 3. Проходы (Walking Path Interference)
        # Проверяем, не пересекают ли объекты пути движения
        for path in graph.walking_paths:
            if len(path) < 2:
                continue
            p1, p2 = path[0], path[1]
            
            # Представляем путь как отрезок от p1 до p2.
            # Для упрощения проверим, не лежит ли центр какого-либо крупного объекта близко к этому отрезку.
            for obj in graph.objects:
                if obj.label in ("wall", "floor", "door", "window", "doorway", "ceiling"):
                    continue
                
                ox1, oy1, ox2, oy2 = obj.bbox
                o_cx = (ox1 + ox2) / 2
                o_cy = (oy1 + oy2) / 2
                
                # Расстояние от точки (o_cx, o_cy) до отрезка p1-p2
                # Векторы
                ax, ay = o_cx - p1[0], o_cy - p1[1]
                bx, by = p2[0] - p1[0], p2[1] - p1[1]
                
                # Проекция
                len_b_sq = bx*bx + by*by
                if len_b_sq > 0:
                    t = max(0.0, min(1.0, (ax*bx + ay*by) / len_b_sq))
                    proj_x = p1[0] + t * bx
                    proj_y = p1[1] + t * by
                    dist_to_path = ((o_cx - proj_x)**2 + (o_cy - proj_y)**2)**0.5
                    
                    if dist_to_path < 0.12:  # Облако слишком близко к пути прохода
                        issues.append(f"Object '{obj.label}' interferes with primary walking path")
                        recommendations.append(f"Reposition the {obj.label} to ensure a clear pathway width of at least 90cm.")
                        deductions += 0.15
                        break

        # 4. Доступ к кровати (Bed spacing)
        beds = [o for o in graph.objects if o.label == "bed"]
        for bed in beds:
            # Идеально кровать должна иметь свободное место по бокам (если двуспальная)
            bx1, by1, bx2, by2 = bed.bbox
            width = bx2 - bx1
            if width > 0.25:  # Двуспальная кровать
                # Проверяем объекты слева и справа
                left_blocked = False
                right_blocked = False
                for obj in graph.objects:
                    if obj.label == "bed" or obj.label in ("wall", "floor", "ceiling"):
                        continue
                    ox1, oy1, ox2, oy2 = obj.bbox
                    
                    # Проверяем перекрытие по Y и близость по X
                    y_overlap = max(by1, oy1) < min(by2, oy2)
                    if y_overlap:
                        if ox2 < bx1 and (bx1 - ox2) < 0.1:
                            left_blocked = True
                        if ox1 > bx2 and (ox1 - bx2) < 0.1:
                            right_blocked = True
                
                if left_blocked and right_blocked:
                    issues.append("Double bed is blocked from both sides")
                    recommendations.append("Ensure at least 60cm clearance on both sides of the bed for comfortable access.")
                    deductions += 0.2
                elif left_blocked or right_blocked:
                    # Односторонняя блокировка — допустимо, но не идеально
                    pass

        # 5. ТВ позади посадочного места (TV behind seating)
        for s in sofas:
            s_cy = (s.bbox[1] + s.bbox[3]) / 2
            for t in tvs:
                t_cy = (t.bbox[1] + t.bbox[3]) / 2
                s_cx = (s.bbox[0] + s.bbox[2]) / 2
                t_cx = (t.bbox[0] + t.bbox[2]) / 2
                if s_cy > t_cy and abs(s_cx - t_cx) < 0.2:
                    issues.append("TV is positioned behind the primary seating area")
                    recommendations.append("Reposition the TV opposite the seating area so it remains visible.")
                    deductions += 0.15

        # 6. Блокировка естественного освещения крупными объектами
        windows = [o for o in graph.objects if o.label == "window"]
        for w in windows:
            wx1, wy1, wx2, wy2 = w.bbox
            for obj in graph.objects:
                if obj.label in ("window", "door", "floor", "wall", "ceiling", "carpet"):
                    continue
                ox1, oy1, ox2, oy2 = obj.bbox
                if max(wx1, ox1) < min(wx2, ox2):
                    if oy1 > wy2 and (oy1 - wy2) < 0.15 and (oy2 - oy1) > 0.3:
                        issues.append(f"Tall object ({obj.label}) obstructs natural lighting from window")
                        recommendations.append(f"Move the tall {obj.label} away from the window window pane to maximize natural light.")
                        deductions += 0.1
                        break

        # 7. Баланс мебели (Furniture Balance)
        left_count = sum(1 for o in graph.objects if o.label not in ("floor", "wall", "ceiling") and (o.bbox[0] + o.bbox[2])/2 < 0.5)
        right_count = sum(1 for o in graph.objects if o.label not in ("floor", "wall", "ceiling") and (o.bbox[0] + o.bbox[2])/2 >= 0.5)
        total_non_structural = left_count + right_count
        if total_non_structural > 3:
            imbalance = abs(left_count - right_count) / total_non_structural
            if imbalance > 0.6:
                issues.append("Visual weight is heavily imbalanced in the room")
                recommendations.append("Distribute large furniture pieces more evenly between the left and right sides of the room.")
                deductions += 0.08

        # Итоговый скор
        score = max(0.0, min(1.0, 1.0 - deductions))
        is_valid = score >= 0.7

        return LayoutValidationResult(
            is_valid=is_valid,
            score=round(score, 2),
            issues=issues,
            recommendations=recommendations
        )
