import asyncio
import os
import sys

from dotenv import load_dotenv

# Add the project root to sys.path to allow imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
load_dotenv()

from providers.generation.huggingface_provider import HuggingFaceProvider
from core.config.loader import load_config
from core.logging.logger import setup_logging

async def test_hf_key():
    print("--- Hugging Face API Key Validation ---")
    
    # 1. Setup logging and config
    setup_logging(level="INFO")
    config = load_config()
    
    api_key = config.get("generation.huggingface.api_key")
    if not api_key:
        print("ERROR: Set HF_TOKEN in .env or generation.huggingface.api_key in config.yaml")
        return

    print(f"Using Model ID: {config.get('generation.huggingface.model_id')}")
    print("Sending test request (text-to-image)...")

    # 2. Instantiate provider
    provider = HuggingFaceProvider()
    
    try:
        # 3. Simple generation test
        # We use a very simple prompt to minimize generation time
        result_path = await provider.generate_image(
            prompt="A simple minimalist chair in a white room, professional photography",
            width=512,
            height=512,
            num_inference_steps=20
        )
        
        if os.path.exists(result_path):
            print(f"\nSUCCESS! Image generated and saved to: {result_path}")
            print("Your Hugging Face API key is VALID and working.")
        else:
            print(f"\nFAILED: Provider returned path {result_path} but file does not exist.")
            
    except Exception as e:
        print(f"\nCRITICAL ERROR: {e}")
        print("\nPossible reasons:")
        print("1. Invalid API Key")
        print("2. Model is too large or currently unavailable")
        print("3. No Internet connection")
        print("4. Rate limit reached")

if __name__ == "__main__":
    asyncio.run(test_hf_key())
