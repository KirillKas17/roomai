"""
Core Router Package

Contains routing and composition components for the design pipeline.
"""
from core.router.design_llm_brain import DesignLLMBrain
from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput, DesignBrief
from core.router.prompt_composer import PromptComposer

__all__ = [
    "DesignLLMBrain",
    "IntentExpansionLayer",
    "ExpansionInput",
    "DesignBrief",
    "PromptComposer",
]