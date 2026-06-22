# TEST COVERAGE REPORT

**Status:** Broken / Untested

## 1. Test Collection Failure
- `pytest` currently fails to collect tests due to `ModuleNotFoundError` for internal packages (`core`, `api`, `providers`). This indicates a missing `__init__.py` structure at the root level or missing `PYTHONPATH` configuration in `pytest.ini`.

## 2. Existing Test Coverage (Based on file presence)
- **API Tests:** Minimal (`test_health.py`).
- **Core Tests:** Basic unit tests (`test_config.py`, `test_pipeline.py`, `test_router.py`).
- **Provider Tests:** Only the mock provider (`test_local_basic_provider.py`) has tests. Real providers (YOLO, SAM, SD) are untested.
- **Validation Tests:** End-to-end simulation tests (`test_pipelines.py`) exist but are failing to run.

## 3. Untested Critical Systems (Gaps)
- **Upload Flow:** No tests for file validation, security, or error handling.
- **Vision Providers:** YOLO, SAM, and Depth detection are completely untested. No validation for VRAM lifecycle during detection.
- **Generation Orchestration:** The `PipelineExecutor` tests are broken. No tests verify if `IntentRouter` correctly maps to parameters.
- **Cache Reuse:** `RuntimeCache` is completely untested.
- **SSE Streaming:** The task streaming endpoint is untested for client disconnects or state updates.
- **Error Handling & Fallback:** No tests simulate CUDA OOM or provider failure to check if the fallback logic (e.g., resolution downgrade) actually triggers and succeeds.

## 4. Fake/Mock Tests
- Many tests likely rely on mocked objects rather than testing the real integration, making them less valuable for production readiness.
