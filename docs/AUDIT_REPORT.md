# AUDIT REPORT — ARCHITECTURE INTEGRITY & COUPLING

**Status:** High-Level Technical Debt Detected

## 1. Clean Architecture Violations
- **Violation of RULE 2 (Provider Abstraction):** 
  - `core/pipeline/executor.py` directly instantiates `LocalStorageService`, `SceneAnalyzer`, and `PromptEnhancer` instead of using dependency injection or the `ProviderRegistry`.
  - `api/routes/upload.py` and `api/routes/vision.py` directly import and instantiate `LocalStorageService`, `SAMProvider`, and `YOLOProvider`.
- **Impact:** Makes testing extremely difficult and breaks the future cloud extraction path (Part 9 of Phase 9), as business logic is hardcoupled to local implementations.

## 2. State Management & Persistence Issues
- **Volatile In-Memory State:** Tasks are stored in `app.state.tasks_store` (a simple dictionary in `main.py`). This means all tasks and states are lost on server restart.
- **Queue Fragility:** `core/queue/manager.py` uses `asyncio.Queue` which is also in-memory.
- **Database Disconnect:** SQLAlchemy models exist (`core/database/models.py`), but are completely unused by the API layer, which relies on the volatile state.

## 3. Asynchronous Flow & Orchestration
- **Task Streaming (SSE):** Implemented in `api/routes/tasks.py`. It works but relies heavily on the volatile `tasks_store`.
- **Pipeline Execution:** The 9-stage pipeline works but is monolithic. Error recovery was added for SD resolution downgrade, but full pipeline recovery (e.g., resuming a failed task) is impossible without persistence.

## 4. Scaling & Migration Blockers
- **Cloud Migration Blocker:** The hard coupling to local file paths (e.g., `os.path.join`) across providers and core modules will break in a distributed cloud environment (e.g., AWS S3).
- **Mobile Integration Blocker:** Real sessions and user authentication are missing, making the API stateful per server instance rather than per user.
