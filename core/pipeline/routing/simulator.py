from typing import Dict, Any, Tuple
from core.pipeline.routing.policy_engine import PolicyEngine
from core.logging.logger import get_logger

logger = get_logger()

class PolicySimulator:
    """
    Dry-run simulation engine for SRE policies before pipeline execution.
    Predicts cost and latency, ensuring SLA compliance beforehand.
    """
    @staticmethod
    def simulate_pipeline(
        intent: str,
        has_mask: bool,
        has_depth: bool,
        fast_mode: bool
    ) -> Tuple[bool, Dict[str, Any], str]:
        policy_engine = PolicyEngine.get_instance()
        policy = policy_engine.get_policy()
        
        # 1. Fetch provider registry estimates from policy config
        providers = policy.get("providers", {})
        vision = providers.get("vision", {})
        generation = providers.get("generation", {})
        llm = providers.get("llm", {})
        storage = providers.get("storage", {})
        
        # 2. Sum up estimated cost & latency for dry-run
        est_cost = 0.0
        predicted_latency = 0.0
        
        # Vision costs
        est_cost += vision.get("primary", {}).get("cost_per_call", 0.0)
        predicted_latency += vision.get("primary", {}).get("latency_p95", 0.0)
        
        if has_mask:
            est_cost += vision.get("secondary", {}).get("cost_per_call", 0.0)
            predicted_latency += vision.get("secondary", {}).get("latency_p95", 0.0)
            
        if has_depth:
            est_cost += vision.get("tertiary", {}).get("cost_per_call", 0.0)
            predicted_latency += vision.get("tertiary", {}).get("latency_p95", 0.0)
            
        # LLM costs
        est_cost += llm.get("primary", {}).get("cost_per_token", 0.0) * 1500  # Estimate 1500 tokens
        predicted_latency += llm.get("primary", {}).get("latency_p95", 0.0)
        
        # Generation costs (we auto-downgrade to SDXL in production to satisfy SLA)
        est_cost += generation.get("primary", {}).get("cost_per_call", 0.0)
        predicted_latency += generation.get("primary", {}).get("latency_p95", 0.0)
        
        # Storage cost
        est_cost += 0.00010  # Raw estimate for 1 image write
        predicted_latency += storage.get("primary", {}).get("latency_p95", 0.0)
        
        # 3. Validate simulated values against SRE policies
        is_compliant, reason = policy_engine.validate_cost_and_latency(predicted_latency, est_cost)
        
        simulation_report = {
            "intent": intent,
            "estimated_total_cost_usd": est_cost,
            "predicted_total_latency_sec": predicted_latency,
            "is_compliant": is_compliant,
            "model_route": generation.get("primary", {}).get("model", "fal-ai/controlnet/sdxl/depth"),
            "reason": reason
        }
        
        logger.info(
            f"[Simulator] Pipeline dry-run result: Compliant={is_compliant} | "
            f"Est Cost: ${est_cost:.5f} | Est Latency: {predicted_latency:.2f}s | Route: {simulation_report['model_route']}"
        )
        
        return is_compliant, simulation_report, reason
