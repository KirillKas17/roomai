from core.logging.logger import get_logger

logger = get_logger()


class SceneGraphConsistencyValidator:
    """Валидатор и авто-восстановитель целостности графа сцены."""

    def validate_and_repair(self, scene_graph_dict: dict) -> tuple[dict, bool]:
        """
        Проверяет граф на наличие циклов и сирот.
        Возвращает кортеж: (исправленный_граф, было_ли_восстановление).
        """
        if not scene_graph_dict or "nodes" not in scene_graph_dict:
            return scene_graph_dict, False

        nodes = scene_graph_dict["nodes"]
        node_ids = {n.get("uuid") for n in nodes if n.get("uuid")}
        
        repaired = False

        # 1. Детекция и исправление сирот (orphan detection)
        for node in nodes:
            parent_uuid = node.get("parent_uuid")
            if parent_uuid and parent_uuid not in node_ids:
                logger.warning(
                    f"[SceneGraph Hardening] Found orphan node: {node.get('uuid')} "
                    f"pointing to parent {parent_uuid}. Resetting parent_uuid to None."
                )
                node["parent_uuid"] = None
                repaired = True

        # 2. Детекция и исправление циклов (cycle detection)
        parent_map = {n.get("uuid"): n.get("parent_uuid") for n in nodes if n.get("uuid")}

        for node in nodes:
            node_uuid = node.get("uuid")
            if not node_uuid:
                continue

            visited = set()
            curr = node_uuid
            cycle_detected = False

            while curr:
                if curr in visited:
                    cycle_detected = True
                    break
                visited.add(curr)
                curr = parent_map.get(curr)

            if cycle_detected:
                logger.error(
                    f"[SceneGraph Hardening] Cycle detected starting from node {node_uuid}. "
                    f"Breaking the cycle by resetting node parent to None."
                )
                node["parent_uuid"] = None
                parent_map[node_uuid] = None
                repaired = True

        return scene_graph_dict, repaired
