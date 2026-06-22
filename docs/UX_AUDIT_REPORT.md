# UX AUDIT REPORT

**Status:** Improved but retains prototype artifacts

## 1. Friction Points
- **Silent Failures:** If a user clicks outside a YOLO bounding box, the API might return an empty mask, but the UI does not clearly communicate "No object detected here."
- **Download/Export:** The "Save" button in the results section relies on browser-side saving or a mocked export API, which might fail silently or provide unoptimized files.

## 2. Latency Perception Problems
- **Initial Load:** Upon image upload, the UI switches to "Analyzing..." and blocks the user while YOLO runs. If the user uploads a 10MB image, the delay before the editor appears can be frustrating.
- **Model Loading:** The first generation task takes significantly longer because SD models are lazy-loaded. The SSE timeline shows "Магия генерации...", but the wait time is highly variable, potentially leading users to think the app froze.

## 3. Interaction Dead Ends
- **Advanced Mode:** Exposes technical fields (Seed, Geometry Toggle) that contradict the "Magic UX" philosophy. It's a necessary crutch for debugging but bad for final consumers.
- **Intensity Slider:** Modifies `strength` directly. If `preserve_geometry` (ControlNet) is off, changing intensity drastically alters the image in unpredictable ways, confusing non-technical users.
