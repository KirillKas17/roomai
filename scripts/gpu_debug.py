import sys

import torch


def debug_gpu():
    print("--- GPU / CUDA Debug Info ---")
    print(f"Python Version: {sys.version}")
    print(f"Torch Version: {torch.__version__}")
    
    cuda_available = torch.cuda.is_available()
    print(f"CUDA Available: {cuda_available}")
    
    if not cuda_available:
        if "+cpu" in torch.__version__:
            print("WARNING: CPU-only PyTorch build detected.")
        else:
            print("WARNING: CUDA is not available even if this might be a GPU build.")
        
        print("\n--- Troubleshooting ---")
        print("1. Check NVIDIA Drivers (run 'nvidia-smi')")
        print("2. Install CUDA-compatible Torch:")
        print("   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118")
        return

    print(f"CUDA Version: {torch.version.cuda}")
    print(f"cuDNN Version: {torch.backends.cudnn.version()}")
    print(f"Device Count: {torch.cuda.device_count()}")
    
    for i in range(torch.cuda.device_count()):
        props = torch.cuda.get_device_properties(i)
        print(f"\nGPU {i}: {props.name}")
        print(f"  VRAM: {props.total_memory / (1024**2):.0f} MB")
        print(f"  Capability: {props.major}.{props.minor}")
        
    print("\nStatus: GPU STACK OK")

if __name__ == "__main__":
    debug_gpu()
