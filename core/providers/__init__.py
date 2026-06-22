"""
Core Providers Package

Contains provider abstraction layers and implementations for various services:
- DesignReasonerProvider: Abstract interface for design intent reasoning
- OllamaDesignReasoner: Local Ollama-based implementation
- OpenAIDesignReasoner: Placeholder for OpenAI (gpt-4)
- OpenRouterDesignReasoner: Placeholder for OpenRouter
- ClaudeDesignReasoner: Placeholder for Claude (anthropic)
- GeminiDesignReasoner: Placeholder for Gemini (google)
"""
from core.providers.design_reasoner_provider import DesignIntentProfile, DesignReasonerProvider
from core.providers.ollama_design_reasoner import OllamaDesignReasoner
from core.providers.openai_design_reasoner import OpenAIDesignReasoner
from core.providers.openrouter_design_reasoner import OpenRouterDesignReasoner
from core.providers.claude_design_reasoner import ClaudeDesignReasoner
from core.providers.gemini_design_reasoner import GeminiDesignReasoner

__all__ = [
    "DesignIntentProfile",
    "DesignReasonerProvider",
    "OllamaDesignReasoner",
    "OpenAIDesignReasoner",
    "OpenRouterDesignReasoner",
    "ClaudeDesignReasoner",
    "GeminiDesignReasoner",
]