# ARCHITECTURE VALIDATION

**Status:** Sound principles, problematic execution

## 1. Clean Architecture Adherence
- **The Good:** The core separation between `api/`, `core/`, and `providers/` is well-defined. Pydantic is used correctly for DTOs at boundaries.
- **The Bad (Violations):** 
  - `core/pipeline/executor.py` imports and instantiates concrete services (`LocalStorageService`, `SceneAnalyzer`) directly. It should rely on dependency injection or the `ProviderRegistry` for all external interactions.
  - Providers (e.g., `DiffusersProvider`, `DepthProvider`) hardcode local file system paths (`os.path.join(storage_root, ...)`).

## 2. Transport Agnosticism
- The `PipelineExecutor` currently expects paths to local files. To achieve true cloud extraction (running the AI worker on a remote GPU node), the executor must work with URIs (e.g., S3 buckets, presigned URLs) or raw bytes in memory. The current hardcoupling to the local OS filesystem breaks this.

## 3. Replaceability
- Providers implement base classes (`BaseVisionProvider`, `BaseGenerationProvider`), which is excellent. However, the concrete providers often leak implementation details (e.g., `DiffusersProvider` expecting specific kwargs like `control_image_path`).

## 4. Refactor Recommendations
1. **Dependency Injection:** Refactor `PipelineExecutor` to accept `StorageService`, `EventDispatcher`, and `ModelManager` via its constructor.
2. **Abstract File Paths:** Introduce an `AssetManager` that handles URI resolution so providers don't care if a file is on `C:\` or `s3://`.
3. **Database Integration:** Rip out `app.state.tasks_store` and wire `api/routes/tasks.py` to the SQLAlchemy session.
