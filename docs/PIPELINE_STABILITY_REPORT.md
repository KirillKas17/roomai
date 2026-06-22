# PIPELINE STABILITY REPORT

**Status:** Fragile under stress / Lack of persistence

## 1. Task Lifecycle Integrity
- **Issue:** Tasks are stored in memory (`app.state.tasks_store`). If the server crashes during `PipelineStage.GENERATION`, the task is permanently lost. There is no mechanism to resume or recover interrupted tasks.
- **Risk:** High.

## 2. VRAM Lifecycle & Race Conditions
- **Issue:** `ModelLifecycleManager` unloads models to save VRAM. If multiple tasks arrive concurrently (e.g., two users click different objects), the manager might unload YOLO for User A while User B is trying to use it. The queue is currently single-worker, mitigating this, but it severely limits throughput and scalability.
- **Risk:** High (Blocks scaling).

## 3. Error Handling & Retries
- **Issue:** Fallback logic exists for downgrading resolution on failure in SD. However, if SAM or Depth fails, the pipeline raises an exception and marks the task as `FAILED`. There is no automatic retry for transient provider errors.
- **Risk:** Medium.

## 4. Cache Consistency
- **Issue:** `RuntimeCache` saves artifacts based on image hash and task type. There is no cache invalidation strategy or TTL (Time-to-Live). The disk will eventually fill up.
- **Risk:** Medium.

## 5. Artifact Persistence
- **Issue:** `ArtifactRegistry` is mocked. `PipelineStage.CREATE_VERSION` generates a random UUID but does not actually save version lineage or artifacts to the database.
- **Risk:** High (Core feature missing).
