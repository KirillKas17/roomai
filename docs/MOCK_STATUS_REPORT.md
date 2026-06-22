# MOCK & FAKE IMPLEMENTATION STATUS

**Status:** Significant Mock Presence

| Component | Status | Risk | Required Action |
| :--- | :--- | :--- | :--- |
| `api/routes/projects.py` | **MOCK** | High (Blocks real usage) | Implement SQLAlchemy DB integration. |
| `api/routes/versions.py` | **MOCK** | High (Blocks versioning) | Connect to real database and ArtifactRegistry. |
| `providers.generation.local_basic_provider` | **MOCK** | Low (Used for fast dev) | None, keep as fallback but ensure default is SD. |
| `providers.vision.style_provider` | **MOCK** | Medium | Uses random choices or hardcoded logic. Needs real vision classification model (e.g., CLIP). |
| `core.scene_analysis.scene_graph` | **PARTIAL** | Medium | `room_type` is hardcoded to "living_room". `lighting` is hardcoded. Needs real classifiers. |
| `api.routes.vision.semantic_map` | **PARTIAL** | Medium | `walls`, `floor`, `ceiling` are empty lists. YOLO only provides objects. |
