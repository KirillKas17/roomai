# Local Runtime Guide

## Requirements
- **OS:** Windows 10/11
- **Python:** 3.11+
- **GPU:** NVIDIA GTX 1060+ (6GB+ VRAM recommended)
- **Ollama:** Installed and running (`ollama pull qwen2.5:7b-instruct`)

## Quick Start
1. Clone the repository.
2. Ensure you have a virtual environment:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Run the startup script:
   ```bash
   start_roomai.bat
   ```

## Startup Checks
The system automatically checks:
- Python version and dependencies.
- CUDA availability and VRAM size.
- Ollama server status and required models.
- Directory structure.

## Troubleshooting
- **CUDA not found:** Ensure NVIDIA drivers are up to date and `torch` is installed with CUDA support.
- **Ollama Down:** Start the Ollama application manually.
- **Out of Memory (OOM):** Enable `low_vram_mode` and `attention_slicing` in `config.yaml`.

## Debugging
Open `http://127.0.0.1:8000/frontend/debug.html` to see the live status of the AI stack and GPU usage.
