import os
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from core.logging.logger import get_logger

logger = get_logger()


class BaseSceneOperation(BaseModel, ABC):
    operation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: str
    dependency_uuids: List[str] = Field(default_factory=list)
    scene_state_hash_before: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @abstractmethod
    async def execute(self, image_path: str, mask_path: Optional[str], context: Any) -> str:
        """
        Executes the scene operation on the given image with the provided mask.
        Returns the path to the resulting image.
        """
        pass

    @abstractmethod
    async def rollback(self, image_path: str, context: Any) -> str:
        """
        Rolls back the operation, returning the image to its state prior to execution.
        """
        pass

    @abstractmethod
    def apply_to_graph(self, graph: Any) -> Any:
        """
        Applies operation changes to the SceneRuntimeGraph and returns a StateDelta.
        """
        pass


class RemoveObjectOperation(BaseSceneOperation):
    type: str = "remove_object"
    targets: List[str] = Field(default_factory=list)

    async def execute(self, image_path: str, mask_path: Optional[str], context: Any) -> str:
        logger.info(f"[RemoveObjectOperation] Executing remove for targets {self.targets} on {image_path}")
        return image_path

    async def rollback(self, image_path: str, context: Any) -> str:
        logger.info(f"[RemoveObjectOperation] Rollback requested for {self.operation_id}")
        return image_path

    def apply_to_graph(self, graph: Any) -> Any:
        from core.generation.session_manager import StateDelta
        modified = []
        removed = []
        new_nodes = []
        for node in graph.nodes:
            if node.node_uuid in self.targets or node.object_id in self.targets:
                original_node_dump = node.model_dump()
                modified.append(original_node_dump)
                removed.append(node.node_uuid)
            else:
                new_nodes.append(node)
        graph.nodes = new_nodes
        
        delta = StateDelta(
            revision_id=graph.revision_id + 1,
            parent_revision_id=graph.revision_id,
            operation_id=self.operation_id,
            modified_nodes=modified,
            removed_node_uuids=removed
        )
        graph.revision_id += 1
        graph.state_hash = graph.calculate_state_hash()
        return delta


class ReplaceObjectOperation(BaseSceneOperation):
    type: str = "replace_object"
    prompt: str
    targets: List[str] = Field(default_factory=list)

    async def execute(self, image_path: str, mask_path: Optional[str], context: Any) -> str:
        logger.info(f"[ReplaceObjectOperation] Executing replace with prompt '{self.prompt}' on {image_path}")
        return image_path

    async def rollback(self, image_path: str, context: Any) -> str:
        logger.info(f"[ReplaceObjectOperation] Rollback requested for {self.operation_id}")
        return image_path

    def apply_to_graph(self, graph: Any) -> Any:
        from core.generation.session_manager import StateDelta
        modified = []
        for node in graph.nodes:
            if node.node_uuid in self.targets or node.object_id in self.targets:
                original_node_dump = node.model_dump()
                node.label = self.prompt
                if node.provenance:
                    node.provenance.edit_operations_history.append(self.operation_id)
                modified.append(original_node_dump)
                
        delta = StateDelta(
            revision_id=graph.revision_id + 1,
            parent_revision_id=graph.revision_id,
            operation_id=self.operation_id,
            modified_nodes=modified
        )
        graph.revision_id += 1
        graph.state_hash = graph.calculate_state_hash()
        return delta


class RecolorObjectOperation(BaseSceneOperation):
    type: str = "recolor_object"
    color: str
    targets: List[str] = Field(default_factory=list)

    async def execute(self, image_path: str, mask_path: Optional[str], context: Any) -> str:
        logger.info(f"[RecolorObjectOperation] Executing recolor to '{self.color}' on {image_path}")
        return image_path

    async def rollback(self, image_path: str, context: Any) -> str:
        logger.info(f"[RecolorObjectOperation] Rollback requested for {self.operation_id}")
        return image_path

    def apply_to_graph(self, graph: Any) -> Any:
        from core.generation.session_manager import StateDelta
        modified = []
        for node in graph.nodes:
            if node.node_uuid in self.targets or node.object_id in self.targets:
                original_node_dump = node.model_dump()
                node.material.color_hex = self.color
                try:
                    c = self.color.lstrip('#')
                    if len(c) == 3:
                        c = ''.join(char*2 for char in c)
                    if len(c) == 6:
                        node.material.color_rgb = [int(c[i:i+2], 16) for i in (0, 2, 4)]
                except Exception as e:
                    logger.warning(f"Could not parse color '{self.color}' to RGB: {e}")
                if node.provenance:
                    node.provenance.edit_operations_history.append(self.operation_id)
                modified.append(original_node_dump)
                
        delta = StateDelta(
            revision_id=graph.revision_id + 1,
            parent_revision_id=graph.revision_id,
            operation_id=self.operation_id,
            modified_nodes=modified
        )
        graph.revision_id += 1
        graph.state_hash = graph.calculate_state_hash()
        return delta


class MoveObjectOperation(BaseSceneOperation):
    type: str = "move_object"
    targets: List[str] = Field(default_factory=list)
    dx: float = 0.0
    dy: float = 0.0

    async def execute(self, image_path: str, mask_path: Optional[str], context: Any) -> str:
        logger.info(f"[MoveObjectOperation] Moving targets {self.targets} by ({self.dx}, {self.dy})")
        return image_path

    async def rollback(self, image_path: str, context: Any) -> str:
        logger.info(f"[MoveObjectOperation] Rollback move for targets {self.targets}")
        return image_path

    def apply_to_graph(self, graph: Any) -> Any:
        from core.generation.session_manager import StateDelta
        modified = []
        for node in graph.nodes:
            if node.node_uuid in self.targets or node.object_id in self.targets:
                original_node_dump = node.model_dump()
                node.bbox[0] += self.dx
                node.bbox[2] += self.dx
                node.bbox[1] += self.dy
                node.bbox[3] += self.dy
                if node.provenance:
                    node.provenance.edit_operations_history.append(self.operation_id)
                modified.append(original_node_dump)
                
        delta = StateDelta(
            revision_id=graph.revision_id + 1,
            parent_revision_id=graph.revision_id,
            operation_id=self.operation_id,
            modified_nodes=modified
        )
        graph.revision_id += 1
        graph.state_hash = graph.calculate_state_hash()
        return delta


class RelightRegionOperation(BaseSceneOperation):
    type: str = "relight_region"
    targets: List[str] = Field(default_factory=list)
    light_source_direction: List[float] = [0.0, 1.0, 0.0]
    ambient_intensity: float = 1.0
    shadow_softness: float = 0.5

    async def execute(self, image_path: str, mask_path: Optional[str], context: Any) -> str:
        logger.info(f"[RelightRegionOperation] Relighting targets {self.targets}")
        return image_path

    async def rollback(self, image_path: str, context: Any) -> str:
        logger.info(f"[RelightRegionOperation] Rollback relight for targets {self.targets}")
        return image_path

    def apply_to_graph(self, graph: Any) -> Any:
        from core.generation.session_manager import StateDelta
        modified = []
        for node in graph.nodes:
            if node.node_uuid in self.targets or node.object_id in self.targets:
                original_node_dump = node.model_dump()
                node.lighting.light_source_direction = self.light_source_direction
                node.lighting.ambient_intensity = self.ambient_intensity
                node.lighting.shadow_softness = self.shadow_softness
                if node.provenance:
                    node.provenance.edit_operations_history.append(self.operation_id)
                modified.append(original_node_dump)
                
        delta = StateDelta(
            revision_id=graph.revision_id + 1,
            parent_revision_id=graph.revision_id,
            operation_id=self.operation_id,
            modified_nodes=modified
        )
        graph.revision_id += 1
        graph.state_hash = graph.calculate_state_hash()
        return delta


# Registry mapping string names to class types for easy deserialization
OPERATION_REGISTRY = {
    "remove_object": RemoveObjectOperation,
    "replace_object": ReplaceObjectOperation,
    "recolor_object": RecolorObjectOperation,
    "move_object": MoveObjectOperation,
    "relight_region": RelightRegionOperation
}

def deserialize_operation(data: dict) -> BaseSceneOperation:
    op_type = data.get("type")
    cls = OPERATION_REGISTRY.get(op_type)
    if not cls:
        raise ValueError(f"Unknown operation type: {op_type}")
    return cls(**data)

