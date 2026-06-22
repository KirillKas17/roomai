# DEAD CODE & UNUSED ASSETS REPORT

**Status:** Moderate Code Bloat

## 1. Abandoned Modules
- **`providers/llm/ollama_provider.py`**
  - *Why it is dead:* The `AutoPromptBuilder` uses a static dictionary for prompt generation. The Ollama integration is never registered in `main.py` or used anywhere.
  - *Safe Removal Strategy:* Delete the file and the corresponding base abstract method if not planned for future use, or leave it explicitly marked as deprecated.
  - *Risk Level:* Low.

## 2. Stub/Unimplemented Utilities
- **`core/storage/hardener.py`**
  - *Why it is dead:* Exists, but likely contains empty stubs for deduplication or cleanup (based on project inspection). Needs to be implemented or removed.
  - *Risk Level:* Low.

## 3. Disconnected Data Models
- **`core/database/models.py`**
  - *Why it is dead:* Full SQLAlchemy schema defined for `Project`, `Task`, `Asset`, but the API layer (`api/routes/*`) uses Pydantic DTOs and an in-memory dictionary.
  - *Risk Level:* Medium (Causes confusion regarding the source of truth for data).
