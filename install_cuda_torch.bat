@echo off
setlocal

echo --- RoomAI CUDA Installer ---
echo Targeting: NVIDIA GPU (GTX 1660 Super recommended)
echo Required Build: CUDA 11.8

echo.
echo 1. Uninstalling current Torch...
pip uninstall -y torch torchvision torchaudio

echo.
echo 2. Purging pip cache...
pip cache purge

echo.
echo 3. Installing CUDA 11.8 compatible Torch...
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

echo.
echo 4. Verifying installation...
python -c "import torch; print(f'Torch: {torch.__version__}'); print(f'CUDA Available: {torch.cuda.is_available()}'); print(f'GPU: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"N/A\"}')"

if %errorlevel% neq 0 (
    echo.
    echo ERROR: Installation failed or GPU still not detected.
    echo Please ensure NVIDIA drivers are installed.
) else (
    echo.
    echo SUCCESS: CUDA-compatible Torch installed!
)

pause
