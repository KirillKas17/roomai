from core.router.renderers.base import BaseProviderRenderer
from core.router.renderers.flux import FluxRenderer
from core.router.renderers.sdxl import SDXLRenderer
from core.router.renderers.gpt import GPTImageRenderer
from core.router.renderers.imagen import ImagenRenderer
from core.router.renderers.legacy import LegacyRenderer

class ModelRouter:
    def get_renderer(self, provider_name: str) -> BaseProviderRenderer:
        provider_norm = provider_name.lower().strip()
        
        if "flux" in provider_norm:
            return FluxRenderer()
        elif "gpt" in provider_norm or "dall-e" in provider_norm or "openai" in provider_norm:
            return GPTImageRenderer()
        elif "imagen" in provider_norm:
            return ImagenRenderer()
        elif "legacy" in provider_norm:
            return LegacyRenderer()
        else:
            # Default fallback to SDXL for standard diffusion models (juggernaut, sdxl_inpaint, controlnet, etc.)
            return SDXLRenderer()
