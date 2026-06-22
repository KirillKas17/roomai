import asyncio
import os
import platform
import sys

import httpx
import psutil
import torch


def check_system():
    print("--- System Check ---")
    print(f"OS: {platform.system()} {platform.release()}")
    print(f"Python: {sys.version}")
    
    ram = psutil.virtual_memory()
    print(f"RAM: {ram.total / (1024**3):.2f} GB (Available: {ram.available / (1024**3):.2f} GB)")
    
    if ram.total < 8 * (1024**3):
        print("WARNING: Less than 8GB RAM detected. Performance may be slow.")

def check_python_deps():
    print("\n--- Python Dependencies ---")
    deps = ["torch", "diffusers", "transformers", "cv2", "PIL", "fastapi", "uvicorn", "pydantic", "sqlalchemy", "yaml"]
    missing = []
    for dep in deps:
        try:
            if dep == "cv2":
                import cv2
            elif dep == "PIL":
                from PIL import Image
            elif dep == "yaml":
                import yaml
            else:
                __import__(dep)
            print(f"{dep}: OK")
        except ImportError:
            print(f"{dep}: MISSING")
            missing.append(dep)
    
    if missing:
        print(f"\nERROR: Missing dependencies: {', '.join(missing)}")
        print("Run: pip install -r requirements.txt")
        return False
    return True

def check_gpu():
    print("\n--- GPU & CUDA Check ---")
    
    # Check for CPU build
    if "+cpu" in torch.__version__:
        print("ERROR: CPU-only PyTorch build detected!")
        print("Please run 'install_cuda_torch.bat' to fix this.")
        return False

    if not torch.cuda.is_available():
        print("WARNING: CUDA is not available. Possible causes:")
        print("1. NVIDIA drivers not installed.")
        print("2. PyTorch build does not match CUDA version.")
        print("Running in CPU (Mock/Slow) mode.")
        return False
    
    print(f"CUDA: Available (Version: {torch.version.cuda})")
    print(f"GPU: {torch.cuda.get_device_name(0)}")
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**2)
    print(f"VRAM: {vram:.0f} MB")
    
    if vram < 6000:
        print("WARNING: VRAM < 6GB. Ensure low_vram_mode is enabled in config.yaml.")
    return True

async def check_ollama():
    print("\n--- Ollama Check ---")
    url = "http://localhost:11434/api/tags"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(url)
            if response.status_code == 200:
                print("Ollama: Running")
                models = [m["name"] for m in response.json().get("models", [])]
                target_model = "qwen2.5:7b-instruct"
                # Check for substring as tags often include versions
                if any(target_model in m for m in models):
                    print(f"Model {target_model}: Found")
                else:
                    print(f"WARNING: Model {target_model} not found.")
                    print(f"Run: ollama pull {target_model}")
                return True
    except Exception:
        print("WARNING: Ollama server not reachable at localhost:11434")
    return False

async def check_horde():
    print("\n--- AI Horde Check ---")
    api_key = os.environ.get("AI_HORDE_API_KEY", "")
    if not api_key or api_key == "0000000000":
        print("WARNING: AI_HORDE_API_KEY not set or anonymous. Generation will be slow.")
        return False
    print(f"AI Horde API Key: FOUND ({api_key[:4]}...{api_key[-4:]})")
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=10.0) as client:
            res = await client.get(
                "https://aihorde.net/api/v2/find_user",
                headers={"apikey": api_key, "Client-Agent": "roomai:2.0:antigravity"},
            )
        if res.status_code == 200:
            data = res.json()
            print(f"Horde Account: {data.get('username', 'anonymous')}")
            print(f"Horde Kudos: {data.get('kudos', 0):.0f}")
            return True
        print(f"WARNING: Horde API returned HTTP {res.status_code}")
    except Exception as e:
        print(f"WARNING: Cannot reach AI Horde API: {e}")
    return False


def check_sam_model():
    import yaml
    print("\n--- SAM2 Model Check ---")
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    checkpoint = "models/sam2_hiera_tiny.pt"
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
                checkpoint = config.get("vision", {}).get("sam_checkpoint", checkpoint)
        except Exception:
            pass
    if os.path.exists(checkpoint):
        size_mb = os.path.getsize(checkpoint) / (1024 * 1024)
        print(f"SAM2 checkpoint: OK ({checkpoint}, {size_mb:.1f} MB)")
        return True
    print(f"WARNING: SAM2 checkpoint missing: {checkpoint}")
    print("Object click-segmentation and remove/replace will fail until model is downloaded.")
    print("Download: https://dl.fbaipublicfiles.com/segment_anything_2/072824/sam2_hiera_tiny.pt")
    return False


def check_generation_provider():
    import yaml
    print("\n--- Generation Provider Check ---")
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    if not os.path.exists(config_path):
        config_path = "config.yaml"
        
    provider = "huggingface"
    allow_local = True
    horde_model = "Dreamshaper"
    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_API_KEY")
    
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
                gen_config = config.get("generation", {})
                provider = gen_config.get("provider", "huggingface")
                allow_local = gen_config.get("allow_local_generation", True)
                horde_model = gen_config.get("horde", {}).get("model", horde_model)
                
                hf_config = gen_config.get("huggingface", {})
                if not hf_token and hf_config:
                    hf_token = hf_config.get("api_key")
        except Exception as e:
            print(f"WARNING: Failed to parse config.yaml: {e}")
            
    print(f"Primary Generation Backend: {provider.upper()}")
    print(f"Local GPU Generation: {'ENABLED' if allow_local else 'DISABLED (cloud-only)'}")
    
    if provider == "horde":
        print("Architecture: AI Horde cloud generation (free GPU, no local VRAM pressure)")
        print(f"Horde Model: {horde_model}")
    elif provider == "huggingface":
        print("Architecture: HuggingFace cloud orchestration")
        if hf_token:
            masked_token = hf_token[:4] + "..." + hf_token[-4:] if len(hf_token) > 8 else "***"
            print(f"HuggingFace API Token: FOUND ({masked_token})")
        else:
            print("WARNING: HF_TOKEN not found in env or config.yaml.")
    else:
        print("Architecture: Local diffusers pipeline (requires sufficient VRAM)")
        
    cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
    print(f"HuggingFace Cache Directory: {cache_dir}")

def main():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    check_system()
    deps_ok = check_python_deps()
    check_gpu()
    asyncio.run(check_ollama())
    check_generation_provider()
    asyncio.run(check_horde())
    check_sam_model()
    
    print("\n--- Validation Complete ---")
    if not deps_ok:
        sys.exit(1)

if __name__ == "__main__":
    main()
