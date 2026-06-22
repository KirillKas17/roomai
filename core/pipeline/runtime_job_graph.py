from enum import Enum
from typing import List, Dict, Optional, Any
from api.dto.models import PipelineStage, TaskStatus
from core.logging.logger import get_logger

logger = get_logger()

class JobNodeStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

class JobNode:
    def __init__(self, node_id: str, stage: PipelineStage, dependencies: Optional[List[str]] = None, max_retries: int = 3):
        self.node_id = node_id
        self.stage = stage
        self.dependencies = dependencies or []
        self.status = JobNodeStatus.PENDING
        self.retries = 0
        self.max_retries = max_retries
        self.error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "stage": self.stage.value,
            "dependencies": self.dependencies,
            "status": self.status.value,
            "retries": self.retries,
            "max_retries": self.max_retries,
            "error": self.error
        }


class RuntimeJobGraph:
    def __init__(self, task_id: str):
        self.task_id = task_id
        self.nodes: Dict[str, JobNode] = {}
        self.current_checkpoint: Optional[str] = None

    def add_node(self, node_id: str, stage: PipelineStage, dependencies: Optional[List[str]] = None, max_retries: int = 3) -> None:
        self.nodes[node_id] = JobNode(node_id, stage, dependencies, max_retries)

    def get_ready_nodes(self) -> List[JobNode]:
        """Returns nodes whose dependencies are all completed and that are not yet executed."""
        ready = []
        for node in self.nodes.values():
            if node.status in (JobNodeStatus.PENDING, JobNodeStatus.FAILED) and node.retries < node.max_retries:
                # Check if all dependencies are completed
                deps_ok = all(
                    self.nodes[dep_id].status == JobNodeStatus.COMPLETED
                    for dep_id in node.dependencies
                    if dep_id in self.nodes
                )
                if deps_ok:
                    ready.append(node)
        return ready

    def mark_completed(self, node_id: str) -> None:
        if node_id in self.nodes:
            self.nodes[node_id].status = JobNodeStatus.COMPLETED
            logger.info(f"[Runtime Job Graph] Task {self.task_id}: node '{node_id}' (stage {self.nodes[node_id].stage.value}) COMPLETED")

    def mark_failed(self, node_id: str, error_msg: str) -> bool:
        """Marks node as failed and increments retries. Returns True if retry is possible."""
        if node_id in self.nodes:
            node = self.nodes[node_id]
            node.status = JobNodeStatus.FAILED
            node.retries += 1
            node.error = error_msg
            logger.warning(
                f"[Runtime Job Graph] Task {self.task_id}: node '{node_id}' FAILED (retry {node.retries}/{node.max_retries}). "
                f"Error: {error_msg}"
            )
            return node.retries < node.max_retries
        return False

    def is_completed(self) -> bool:
        return all(node.status == JobNodeStatus.COMPLETED for node in self.nodes.values())

    def is_failed(self) -> bool:
        # Failed if any node has reached max retries and failed
        return any(
            node.status == JobNodeStatus.FAILED and node.retries >= node.max_retries
            for node in self.nodes.values()
        )

    def set_checkpoint(self, checkpoint_name: str) -> None:
        self.current_checkpoint = checkpoint_name
        logger.info(f"[Runtime Job Graph] Task {self.task_id} reached checkpoint: {checkpoint_name}")

    def restore_from_checkpoint(self, checkpoint_name: str) -> None:
        """Restores the graph state by marking all stages up to checkpoint as COMPLETED."""
        self.current_checkpoint = checkpoint_name
        logger.info(f"[Runtime Job Graph] Restoring task {self.task_id} from checkpoint: {checkpoint_name}")
        
        # Simple logical mapping of checkpoint to stages
        checkpoint_order = [
            "PREPROCESS_COMPLETE",
            "MASKS_READY",
            "INPAINT_COMPLETE",
            "RELIGHT_COMPLETE",
            "COMPOSITE_COMPLETE"
        ]
        
        if checkpoint_name not in checkpoint_order:
            logger.warning(f"Unknown checkpoint '{checkpoint_name}', cannot restore.")
            return

        target_idx = checkpoint_order.index(checkpoint_name)
        
        stage_mapping = {
            "PREPROCESS_COMPLETE": [PipelineStage.PREPROCESS, PipelineStage.PROMPT_PARSE],
            "MASKS_READY": [PipelineStage.PREPARE_DEPTH, PipelineStage.MASK_PREPARE],
            "INPAINT_COMPLETE": [PipelineStage.GENERATION],
            "RELIGHT_COMPLETE": [PipelineStage.POSTPROCESS],
            "COMPOSITE_COMPLETE": [PipelineStage.SAVE_RESULTS, PipelineStage.CREATE_VERSION, PipelineStage.COMPLETE]
        }
        
        completed_stages = []
        for i in range(target_idx + 1):
            completed_stages.extend(stage_mapping[checkpoint_order[i]])
            
        for node in self.nodes.values():
            if node.stage in completed_stages:
                node.status = JobNodeStatus.COMPLETED
                node.retries = 0

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "checkpoint": self.current_checkpoint,
            "nodes": {nid: node.to_dict() for nid, node in self.nodes.items()},
            "is_completed": self.is_completed(),
            "is_failed": self.is_failed()
        }
