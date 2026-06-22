import asyncio
import os
import json
from PIL import Image
import numpy as np

# Create audit artifacts directory
os.makedirs('audit_artifacts', exist_ok=True)

# Check config status
from core.config.loader import get_config
config = get_config()

print('=== PART 5: MOCK MODE CHECK ===')
print(f'app.mock_mode: {config.get("app.mock_mode", "NOT SET")}')
print(f'generation.allow_local_generation: {config.get("generation.allow_local_generation", "NOT SET")}')
print(f'generation.provider: {config.get("generation.provider", "NOT SET")}')

# Check vision mock mode
print('\n=== VISION PROVIDER STATUS ===')

# SAM Provider check
from providers.vision.sam_provider import SAMProvider
sam = SAMProvider()
print(f'SAM checkpoint: {sam.checkpoint}')
print(f'SAM checkpoint exists: {os.path.exists(sam.checkpoint)}')
print(f'SAM device: {sam.device}')

# SegFormer check
from providers.vision.segmentation_provider import SemanticSegmentationProvider
seg = SemanticSegmentationProvider()
print(f'SegFormer model: {seg.model_id}')
print(f'SegFormer device: {seg.device}')

# Depth check
from providers.vision.depth_provider import DepthProvider
depth = DepthProvider()
print(f'Depth model: {depth.model_id}')
print(f'Depth device: {depth.device}')

# IC-Light check
from providers.generation.ic_light_provider import ICLightProvider
ic = ICLightProvider.get_instance()
print(f'IC-Light device: {ic.device}')

# Check Horde provider
from providers.generation.horde_provider import AIHordeProvider
horde = AIHordeProvider()
print(f'\n=== HORDE PROVIDER STATUS ===')
print(f'Horde API key configured: {horde.api_key[:4]}... (not anonymous)' if horde.api_key != '0000000000' else 'Horde API key: NOT CONFIGURED (anonymous)')
print(f'Horde default model: {horde.default_model}')
print(f'Horde timeout: {horde.timeout_poll}s')

# Check LocalBasic provider
from providers.generation.local_basic_provider import LocalBasicProvider
local = LocalBasicProvider('data')
print(f'\n=== LOCAL BASIC PROVIDER STATUS ===')
print(f'LocalBasic storage_root: {local.storage_root}')
print(f'LocalBasic class: {local.__class__.__name__}')