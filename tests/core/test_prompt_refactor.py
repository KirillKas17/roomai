# -*- coding: utf-8 -*-
import pytest
import os
from unittest.mock import MagicMock
from core.design_reasoning.semantic_style_reasoner import SemanticStyleReasoner
from core.router.presets import get_preset
from core.router.prompt_composer import PromptComposer

@pytest.mark.asyncio
async def test_scandinavian_alias_and_independence():
    """Проверяет, что скандинавский стиль распознается и независим от warm_modern."""
    reasoner = SemanticStyleReasoner()
    
    # 1. Проверяем планирование стиля по запросу с кириллицей и синонимами
    for style_name in ["scandinavian", "scandi", "сканди", "Скандинавский"]:
        plan = await reasoner.plan_style(prompt="", requested_style=style_name)
        assert plan.style_name == "scandinavian"
        assert "Bright, functional" in plan.description
        assert "light oak" in plan.recommended_materials
        assert "warm_modern" not in plan.style_name

    # 2. Проверяем, что в скандинавском стиле нет материалов из warm_modern
    scand_plan = await reasoner.plan_style(prompt="", requested_style="scandinavian")
    # Материалы warm_modern: walnut, leather, brass, wool, boucle, polished plaster
    # Материалы scandinavian: light oak, pine wood, natural linen, wool knits
    assert "leather" not in scand_plan.recommended_materials
    assert "brass" not in scand_plan.recommended_materials
    assert "polished plaster" not in scand_plan.recommended_materials


def test_presets_dynamic_loading():
    """Проверяет, что presets.py динамически загружает стили из единого источника правды."""
    preset = get_preset("scandinavian")
    assert preset is not None
    assert preset.name == "Scandinavian"
    assert "light oak" in preset.material_palette
    assert "bright natural daylight" in preset.lighting_profile


def test_prompt_composer_structure_and_vocab():
    """Проверяет структуру генерации промпта и работу стилистического словаря."""
    # 1. Проверяем, что простые слова заменяются на стиль-специфичные
    enhanced_sofa = PromptComposer.enhance_word("sofa", "scandinavian")
    assert "minimalist functional wooden sofa" in enhanced_sofa

    enhanced_sofa_japandi = PromptComposer.enhance_word("sofa", "japandi")
    assert "low-profile minimalist sofa" in enhanced_sofa_japandi

    # 2. Проверяем итоговую композицию промпта для скандинавского стиля
    composed = PromptComposer.compose(
        intent="full_redesign",
        style_name="scandinavian",
        custom_prompt="children's bedroom",
        room_type="bedroom"
    )
    
    # Промпт должен содержать тему, стиль, материалы, свет и качество
    assert "children's bedroom" in composed
    assert "Scandinavian interior style" in composed
    assert "light oak" in composed
    assert "bright natural daylight" in composed
    assert "preserve room layout" in composed  # геометрия


@pytest.mark.asyncio
async def test_prompt_trace_debug_logging():
    """Проверяет, что при PROMPT_TRACE=true отладочные сообщения пишутся в лог."""
    # Временно включаем PROMPT_TRACE
    os.environ["PROMPT_TRACE"] = "true"
    
    from api.dto.models import TaskDTO, TaskStatus, TaskType, GenerationRequest
    import uuid
    from core.pipeline.context import PipelineContext
    from core.pipeline.stages.prompt_parse import PromptParseStage
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        type=TaskType.GENERATE,
        status=TaskStatus.PENDING,
        payload=GenerationRequest(
            project_id=uuid.uuid4(),
            prompt="Scandinavian kids bedroom",
            style="scandinavian",
            intent="full_redesign",
            image_path="non_existent.png"  # Указываем несуществующий файл во избежание TypeErrors
        ),
        trace_id="test-trace-123"
    )
    task.result = {"metadata": {}}
    
    # Mock context
    ctx = MagicMock(spec=PipelineContext)
    
    # Добавляем временный лог-синк для loguru
    from loguru import logger as loguru_logger
    logs = []
    handler_id = loguru_logger.add(lambda msg: logs.append(msg), level="INFO")
    
    stage = PromptParseStage()
    try:
        await stage.run(ctx, task)
    finally:
        loguru_logger.remove(handler_id)
        
    log_text = "".join(logs)
        
    assert "PROMPT TRACE START" in log_text
    assert "RAW USER PROMPT" in log_text
    assert "Scandinavian kids bedroom" in log_text
    assert "AFTER STYLE REASONING" in log_text
    assert "FINAL PROVIDER PROMPT" in log_text
    assert "PROMPT TRACE END" in log_text
    
    # Выключаем обратно
    os.environ["PROMPT_TRACE"] = "false"


@pytest.mark.asyncio
async def test_offline_translator_behavior():
    """Проверяет работу нового легковесного переводчика OfflineTranslator."""
    from core.utils.translator import OfflineTranslator
    
    # 1. Английский текст возвращается без изменений
    en_prompt = "modern scandinavian design with wooden floor"
    assert await OfflineTranslator.translate_ru_to_en(en_prompt) == en_prompt
    
    # 2. Пустой текст возвращается как есть
    assert await OfflineTranslator.translate_ru_to_en("") == ""
    assert await OfflineTranslator.translate_ru_to_en("   ") == "   "
    
    # 3. Локальный переводчик заменяет русские слова на английские аналоги
    ru_prompt = "скандинавский стиль"
    translated = await OfflineTranslator.translate_ru_to_en(ru_prompt)
    assert "scandinavian style" in translated.lower()
    
    # 4. Проверяем сложный запрос с действием и объектом
    complex_ru = "замени серый диван на белый кожаный диван"
    translated_complex = await OfflineTranslator.translate_ru_to_en(complex_ru)
    assert "replace" in translated_complex.lower()
    assert "gray" in translated_complex.lower()
    assert "sofa" in translated_complex.lower()
    assert "white leather sofa" in translated_complex.lower()

