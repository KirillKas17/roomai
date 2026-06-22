from typing import Any
from core.logging.logger import get_logger

logger = get_logger()


class ObjectCritic:
    """
    Evaluates object placements: floating furniture, merged objects, duplicated furniture,
    and impossibility check.
    """

    async def evaluate(self, objects_data: list[dict[str, Any]]) -> float:
        """
        Returns object placement score from 0.0 (catastrophic duplication/floating) to 1.0 (perfect placement).
        """
        score = 0.95
        
        # 1. Проверяем дубликаты и слияния (Duplication & Overlap)
        # Если два объекта с одинаковым label сильно пересекаются
        for i in range(len(objects_data)):
            obj1 = objects_data[i]
            x1_1, y1_1, x2_1, y2_1 = obj1["bbox"]
            label1 = obj1["label"].lower()
            
            # Пропускаем архитектуру
            if label1 in ("wall", "floor", "ceiling", "window", "door"):
                continue
                
            for j in range(i + 1, len(objects_data)):
                obj2 = objects_data[j]
                x1_2, y1_2, x2_2, y2_2 = obj2["bbox"]
                label2 = obj2["label"].lower()
                
                if label2 in ("wall", "floor", "ceiling", "window", "door"):
                    continue
                
                # Пересечение bbox'ов
                ix1 = max(x1_1, x1_2)
                iy1 = max(y1_1, y1_2)
                ix2 = min(x2_1, x2_2)
                iy2 = min(y2_1, y2_2)
                
                if ix1 < ix2 and iy1 < iy2:
                    intersect_area = (ix2 - ix1) * (iy2 - iy1)
                    area1 = (x2_1 - x1_1) * (y2_1 - y1_1)
                    area2 = (x2_2 - x1_2) * (y2_2 - y1_2)
                    
                    min_area = min(area1, area2)
                    if min_area > 0:
                        overlap_ratio = intersect_area / min_area
                        
                        # Если объекты одного типа сильно перекрываются -> дубликат
                        if label1 == label2 and overlap_ratio > 0.65:
                            score -= 0.20
                            logger.info(f"Object Critic: Duplicated/overlapping objects detected ({label1} and {label2}, overlap: {overlap_ratio:.2f})")
                        
                        # Если разнородные крупные объекты перекрываются -> merged furniture
                        elif label1 != label2 and overlap_ratio > 0.80 and label1 in ("bed", "sofa", "couch", "table") and label2 in ("bed", "sofa", "couch", "table"):
                            score -= 0.25
                            logger.info(f"Object Critic: Merged furniture detected ({label1} and {label2}, overlap: {overlap_ratio:.2f})")

        # 2. Проверка на левитацию (Floating objects)
        # Если крупный тяжелый объект висит в воздухе (например, диван, стол, кровать, холодильник)
        # То есть нижняя грань y2 находится выше уровня пола (обычно пол находится ниже y=0.6)
        # И под ним нет других поддерживающих объектов
        heavy_items = ("sofa", "couch", "bed", "dining table", "table", "refrigerator", "chair")
        for obj in objects_data:
            label = obj["label"].lower()
            if label in heavy_items:
                x1, y1, x2, y2 = obj["bbox"]
                
                # Если нижняя грань выше y=0.55 (то есть в верхней половине кадра)
                # И нет поддержки снизу
                if y2 < 0.48:
                    # Проверяем, есть ли под ним шкаф, тумба или ковер
                    has_support = False
                    for other in objects_data:
                        if other == obj:
                            continue
                        ox1, oy1, ox2, oy2 = other["bbox"]
                        # other под obj
                        if ox1 < x2 and ox2 > x1 and oy1 >= y2:
                            has_support = True
                            break
                            
                    if not has_support:
                        score -= 0.15
                        logger.info(f"Object Critic: Floating object detected ({label}, bottom y: {y2:.2f})")

        # 3. Проверка на ненормальную окклюзию (Occlusion corruption)
        for i in range(len(objects_data)):
            obj1 = objects_data[i]
            x1_1, y1_1, x2_1, y2_1 = obj1["bbox"]
            label1 = obj1["label"].lower()
            for j in range(len(objects_data)):
                if i == j:
                    continue
                obj2 = objects_data[j]
                x1_2, y1_2, x2_2, y2_2 = obj2["bbox"]
                label2 = obj2["label"].lower()
                if label1 in ("wall", "floor", "ceiling") or label2 in ("wall", "floor", "ceiling"):
                    continue
                ix1 = max(x1_1, x1_2)
                iy1 = max(y1_1, y1_2)
                ix2 = min(x2_1, x2_2)
                iy2 = min(y2_1, y2_2)
                if ix1 < ix2 and iy1 < iy2:
                    intersect_area = (ix2 - ix1) * (iy2 - iy1)
                    area1 = (x2_1 - x1_1) * (y2_1 - y1_1)
                    if area1 > 0:
                        overlap_ratio = intersect_area / area1
                        if overlap_ratio > 0.85 and area1 < (x2_2 - x1_2) * (y2_2 - y1_2) * 0.4:
                            if not (label1 in ("pillow", "cushion", "blanket", "laptop", "book", "vase", "plant") or label2 in ("bed", "sofa", "table", "desk", "shelf")):
                                score -= 0.15
                                logger.info(f"Object Critic: Occlusion corruption detected ({label1} swallowed by {label2}, overlap: {overlap_ratio:.2f})")
                                break

        score = max(0.1, min(1.0, score))
        logger.info(f"Object Critic Result: score = {score:.2f}")
        return round(score, 2)
