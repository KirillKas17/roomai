import os
import numpy as np
from typing import List, Tuple, Dict, Any
from core.scene_analysis.scene_graph import SceneNode, SceneRuntimeGraph

class DirtyRegionCompiler:
    @staticmethod
    def compile_dirty_bbox(
        modified_nodes: List[SceneNode],
        all_nodes: List[SceneNode],
        image_size: Tuple[int, int],
        padding: int = 64
    ) -> Tuple[int, int, int, int]:
        """
        Вычисляет и объединяет bounding boxes для измененных объектов,
        добавляет padding и учитывает перекрытие (overlap merge) с другими объектами.
        Возвращает пиксельные координаты (x1, y1, x2, y2).
        """
        if not modified_nodes:
            return 0, 0, image_size[0], image_size[1]

        width, height = image_size

        px_boxes = []
        for node in modified_nodes:
            box = node.bbox
            is_norm = max(box) <= 1.05
            
            x1 = int(box[0] * width) if is_norm else int(box[0])
            y1 = int(box[1] * height) if is_norm else int(box[1])
            x2 = int(box[2] * width) if is_norm else int(box[2])
            y2 = int(box[3] * height) if is_norm else int(box[3])
            
            px_boxes.append([x1, y1, x2, y2])

        union_x1 = min(box[0] for box in px_boxes)
        union_y1 = min(box[1] for box in px_boxes)
        union_x2 = max(box[2] for box in px_boxes)
        union_y2 = max(box[3] for box in px_boxes)

        union_x1 = max(0, union_x1 - padding)
        union_y1 = max(0, union_y1 - padding)
        union_x2 = min(width, union_x2 + padding)
        union_y2 = min(height, union_y2 + padding)

        changed = True
        while changed:
            changed = False
            for node in all_nodes:
                if node in modified_nodes:
                    continue
                
                box = node.bbox
                is_norm = max(box) <= 1.05
                nx1 = int(box[0] * width) if is_norm else int(box[0])
                ny1 = int(box[1] * height) if is_norm else int(box[1])
                nx2 = int(box[2] * width) if is_norm else int(box[2])
                ny2 = int(box[3] * height) if is_norm else int(box[3])

                ix1 = max(union_x1, nx1)
                iy1 = max(union_y1, ny1)
                ix2 = min(union_x2, nx2)
                iy2 = min(union_y2, ny2)

                if ix2 > ix1 and iy2 > iy1:
                    intersection_area = (ix2 - ix1) * (iy2 - iy1)
                    node_area = (nx2 - nx1) * (ny2 - ny1)
                    if node_area > 0 and (intersection_area / node_area) > 0.10:
                        new_x1 = min(union_x1, nx1)
                        new_y1 = min(union_y1, ny1)
                        new_x2 = max(union_x2, nx2)
                        new_y2 = max(union_y2, ny2)
                        
                        if new_x1 != union_x1 or new_y1 != union_y1 or new_x2 != union_x2 or new_y2 != union_y2:
                            union_x1, union_y1, union_x2, union_y2 = new_x1, new_y1, new_x2, new_y2
                            changed = True

        return union_x1, union_y1, union_x2, union_y2
