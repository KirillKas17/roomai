# PERFORMANCE & VRAM AUDIT

**Target Hardware:** GTX 1660 SUPER 6GB
**Status:** Functioning near limits

## 1. VRAM Bottlenecks
- **6GB Constraint:** The primary bottleneck is VRAM. The system cannot hold Stable Diffusion + ControlNet + SAM2 + YOLOv8 simultaneously.
- **Thrashing:** `ModelLifecycleManager` solves OOM errors by unloading models, but this introduces "VRAM thrashing" (frequent disk-to-VRAM transfers) if users switch tasks rapidly (e.g., segment an object -> generate -> segment another object).

## 2. Latency & Inference Times
- **YOLOv8 Detection:** ~1-2 seconds (acceptable, resident in memory).
- **SAM2 Segmentation:** ~3-6 seconds (includes lazy load time).
- **Stable Diffusion (Inpaint/Img2Img):** ~20-45 seconds depending on steps (20-30) and resolution (512x512 to 768x768).
- **ControlNet:** Adds significant overhead (~30-50% slower generation) and pushes the 6GB VRAM limit hard.

## 3. Cache Efficiency
- `RuntimeCache` effectively mitigates repeated YOLO and Depth detections for the same image.
- **Missed Opportunity:** SAM masks are generated per click. If a user clicks the same object multiple times (slightly different x,y), SAM re-runs. Caching SAM embeddings (image features) instead of just masks would save massive compute time.

## 4. Disk IO
- Models are loaded from disk frequently. On HDDs, this causes severe application lag. SSD/NVMe is implicitly required but not documented as a hard requirement.
