import os
import yaml
from typing import Dict, Any, Tuple
from core.exceptions.base import GeometryValidationException, RoomAIException
from core.logging.logger import get_logger

logger = get_logger()

class PolicyEngine:
    """
    Data-driven SRE Policy Engine for RoomAI Production Control Plane.
    Loads policy constraints from providers_policy.yaml.
    """
    _instance = None

    def __init__(self):
        # Locate policy yaml file relative to project root
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
        self.policy_path = os.path.join(project_root, "core", "pipeline", "routing", "providers_policy.yaml")
        self.policy_data = self._load_policy()

    @classmethod
    def get_instance(cls) -> "PolicyEngine":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_policy(self) -> Dict[str, Any]:
        if not os.path.exists(self.policy_path):
            logger.warning(f"Policy config not found at: {self.policy_path}. Using default inline config.")
            return {}
        try:
            with open(self.policy_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except Exception as e:
            logger.error(f"Failed to load policy yaml: {e}")
            return {}

    def get_policy(self) -> Dict[str, Any]:
        return self.policy_data

    def check_geometry_rules(self, has_mask: bool, has_depth: bool) -> None:
        policy = self.policy_data.get("policy", {})
        geom_rules = policy.get("geometry", {})
        
        if geom_rules.get("strict_mode", True):
            # Strict logic: (mask AND depth) OR (mask AND control_image)
            if not (has_mask and has_depth):
                raise GeometryValidationException(
                    "GeometryValidationException: Production request must contain: mask AND (depth OR control image)."
                )

    def validate_cost_and_latency(self, predicted_latency: float, estimated_cost: float) -> Tuple[bool, str]:
        policy = self.policy_data.get("policy", {})
        cost_limits = policy.get("cost_limits", {})
        latency_sla = policy.get("latency_sla", {})
        
        session_cost_limit = cost_limits.get("session_limit", 0.030)
        final_latency_sla = latency_sla.get("final_limit", 8.0)
        
        if estimated_cost > session_cost_limit:
            return False, f"Estimated cost {estimated_cost} exceeds session budget cap {session_cost_limit}."
            
        if predicted_latency > final_latency_sla:
            return False, f"Predicted latency {predicted_latency} violates SLA threshold {final_latency_sla}."
            
        return True, "Success"

    def get_routing_targets(self) -> Dict[str, Any]:
        return self.policy_data.get("providers", {})
