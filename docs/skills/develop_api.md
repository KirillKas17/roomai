# Навык: Разработка API на FastAPI (develop_api)

Этот навык описывает стандарты разработки и добавления новых HTTP эндпоинтов, валидации входящих данных и обработки ошибок в проекте RoomAI.

---

## 1. Разработка DTO (Pydantic v2)

Все входящие и исходящие данные API должны валидироваться с помощью Pydantic DTO, расположенных в директории `api/dto/`. Напрямую использовать ORM-модели в качестве входных/выходных параметров API запрещено.

### Пример создания DTO:
```python
from pydantic import BaseModel, Field

class ProjectCreateDTO(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Название проекта")
    description: str | None = Field(None, description="Описание проекта")

class ProjectResponseDTO(BaseModel):
    id: str
    name: str
    description: str | None
    created_at: str

    class Config:
        from_attributes = True  # Для Pydantic v2 (аналог orm_mode в v1)
```

---

## 2. Структура роута и Dependency Injection

Все эндпоинты группируются по модулям в папке [api/routes/](file:///C:/Users/1/Desktop/roomai/api/routes/).
Доступ к ресурсам (БД, службы, провайдеры) должен осуществляться через зависимости FastAPI (`Depends`).

### Пример структуры роута:
```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from api.dto.project import ProjectCreateDTO, ProjectResponseDTO
from core.database.session import get_db
from core.database.repository import ProjectRepository

router = APIRouter()

@router.post("/", response_model=ProjectResponseDTO, status_code=201)
async def create_project(
    data: ProjectCreateDTO,
    db: AsyncSession = Depends(get_db)
):
    repo = ProjectRepository(db)
    # Вызов бизнес-логики через репозитории или сервисы
    project = await repo.create(data)
    return project
```

---

## 3. Обработка ошибок

В проекте настроен глобальный обработчик ошибок. Для генерации HTTP ошибок используйте кастомное исключение `RoomAIException` из [core/exceptions/base.py](file:///C:/Users/1/Desktop/roomai/core/exceptions/base.py).

### Правило:
- Не выбрасывайте сырые `HTTPException` или системные ошибки (`ValueError`, `FileNotFoundError`) наружу. Оберните их в `RoomAIException` с понятным кодом ошибки (`code`) и деталями (`details`).

Пример:
```python
from core.exceptions.base import RoomAIException

if not project:
    raise RoomAIException(
        code="project_not_found",
        message="Указанный проект не найден",
        details={"project_id": project_id}
    )
```

---

## 4. Логирование запросов

Используйте логер проекта для записи важных этапов выполнения запросов (особенно ошибок и старта генерации).

```python
from core.logging.logger import get_logger

logger = get_logger()

logger.info("Starting generation pipeline for task {task_id}", task_id=task.id)
logger.error("Failed to apply mask: {error}", error=str(e))
```
**Важно:** Не логгируйте бинарные данные (изображения, base64 строки) и конфиденциальные данные.
