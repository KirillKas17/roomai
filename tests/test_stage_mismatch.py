import os
import re
import pytest
from api.dto.models import TaskDTO

def test_backend_dto_no_stage_field():
    """
    Проверяет, что TaskDTO на бэкенде не содержит поля 'stage',
    но содержит поле 'current_stage'.
    """
    fields = TaskDTO.model_fields
    assert "stage" not in fields, "TaskDTO should not contain 'stage' field directly"
    assert "current_stage" in fields, "TaskDTO must contain 'current_stage' field"

def test_frontend_uses_task_stage_incorrectly():
    """
    Проверяет, что JS-код фронтенда обращается к свойству 'task.stage'
    (которое отсутствует в ответе бэкенда), доказывая рассинхронизацию контракта.
    """
    js_path = r"C:\Users\1\Desktop\roomai\frontend\js\editor\main.js"
    assert os.path.exists(js_path), "main.js not found"

    with open(js_path, "r", encoding="utf-8") as f:
        js_content = f.read()

    # Доказываем, что обращений к task.stage больше нет
    matches = re.findall(r"task\.stage", js_content)
    assert len(matches) == 0, f"Found unexpected task.stage usage (bug): {len(matches)} occurrences"
