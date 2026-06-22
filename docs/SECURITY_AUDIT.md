# SECURITY & DATA SAFETY AUDIT

**Status:** High Risk for Production

## 1. Local File System Vulnerabilities
- **Path Traversal Risk:** The API (`api/routes/upload.py`, `api/routes/vision.py`) relies heavily on `image_id` strings mapping directly to file paths. While `LocalStorageService` tries to resolve these, there is insufficient validation against path traversal attacks (e.g., `../../../etc/passwd`).
- **File Overwrite:** Saved masks and generated results use random UUIDs, which is good. However, project exports (`api/routes/tasks.py -> export_project`) use predictable timestamps, which could lead to race conditions or file locking issues under heavy load.

## 2. In-Memory State Abuse
- **Denial of Service (DoS):** Because tasks are stored in memory without limits, a malicious user could flood the `/api/v1/tasks/` endpoint and cause the Python process to consume all RAM and crash.
- **SSE Connection Limits:** Server-Sent Events hold connections open. There is no limit configured on the number of concurrent SSE connections, which could exhaust server sockets.

## 3. Payload & Prompt Injection
- **No Sanitization:** The `prompt` input from the user is passed directly to the `AutoPromptBuilder` and then to the AI providers. While stable diffusion prompt injection isn't a direct security risk to the host, it can bypass intended application constraints (e.g., NSFW generation if no safety checker is active).
