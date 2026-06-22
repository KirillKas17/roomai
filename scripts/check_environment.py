import sys


def check_environment():
    print("Checking RoomAI environment...")
    
    # Check Python version
    print(f"Python version: {sys.version}")
    
    # Check dependencies
    try:
        import fastapi
        print("FastAPI: OK")
        import torch
        print(f"Torch: OK (CUDA available: {torch.cuda.is_available()})")
    except ImportError as e:
        print(f"ERROR: Missing dependency - {e}")

    print("Environment check complete.")

if __name__ == "__main__":
    check_environment()
