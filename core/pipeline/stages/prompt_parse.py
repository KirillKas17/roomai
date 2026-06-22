import os
import asyncio
from api.dto.models import PipelineStage, TaskDTO
from core.pipeline.context import PipelineContext
from core.pipeline.stages.base import BaseStageHandler
from core.router.auto_prompt_builder import AutoPromptBuilder
from core.scene_analysis.scene_graph_engine import SceneGraphEngine
from core.scene_analysis.reflection_detector import ReflectionDetector
from core.materials.material_reasoner import MaterialReasoner
from core.design_reasoning.semantic_style_reasoner import SemanticStyleReasoner

from core.logging.logger import get_logger

logger = get_logger()


class PromptParseStage(BaseStageHandler):
    stage = PipelineStage.PROMPT_PARSE

    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        analysis = None
        scene_style: str | None = None

        # 1. Извлекаем базовый анализ из старого анализатора (для совместимости)
        if task.payload.request_analysis and task.payload.image_path:
            analysis = await ctx.analyzer.analyze_scene(task.payload.image_path)
            task.result["metadata"]["scene_analysis"] = analysis.model_dump()
            scene_style = analysis.style
            if not task.payload.style:
                task.payload.style = scene_style

        # 2. Вызываем новые аналитические движки Phase-2 в ПАРАЛЛЕЛЬНОМ режиме
        # Это сокращает время ожидания пользователя на 50%+ в облаке.
        img_path = task.payload.image_path

        # Получаем данные детекции YOLO
        if not analysis:
            if img_path and os.path.exists(img_path):
                from providers.vision.object_detection.yolo_provider import YOLOProvider
                objects_data = await YOLOProvider.get_instance().detect(img_path)
            else:
                objects_data = []
        else:
            objects_data = task.result["metadata"]["scene_analysis"].get("objects", [])

        # Подготовка параллельных задач
        async def run_scene_graph():
            from core.generation.runtime_cache import RuntimeCache
            cached = RuntimeCache.get_instance().get_inference(img_path, "scene_graph")
            if cached:
                return cached
            from core.scene_analysis.scene_graph_engine import SceneGraphEngine
            engine = SceneGraphEngine()
            graph = await engine.analyze_scene(img_path, objects_data, trace_id=task.trace_id)
            RuntimeCache.get_instance().set_inference(img_path, "scene_graph", graph.model_dump())
            return graph.model_dump()

        async def run_reflections():
            from core.scene_analysis.reflection_detector import ReflectionDetector
            return (await ReflectionDetector().detect_reflections(img_path, objects_data)).model_dump()

        async def run_materials(graph_data):
            from core.materials.material_reasoner import MaterialReasoner
            from core.scene_analysis.scene_graph_engine import SceneGraphData
            return (await MaterialReasoner().analyze_materials(img_path, SceneGraphData(**graph_data))).model_dump()

        async def run_style():
            from core.design_reasoning.semantic_style_reasoner import SemanticStyleReasoner
            return (await SemanticStyleReasoner().plan_style(
                prompt=task.payload.prompt or "",
                requested_style=task.payload.style or scene_style,
                trace_id=task.trace_id
            )).model_dump()

        # Выполняем Scene Graph и Style Plan первыми, так как они нужны для материалов
        graph_task = asyncio.create_task(run_scene_graph())
        style_task = asyncio.create_task(run_style())
        refl_task = asyncio.create_task(run_reflections())

        scene_graph_dict, style_plan_dict, reflection_dict = await asyncio.gather(
            graph_task, style_task, refl_task
        )

        # Теперь запускаем материалы и эргономику, имея граф
        mat_task = asyncio.create_task(run_materials(scene_graph_dict))

        async def run_layout():
            from core.design_reasoning.layout_reasoner import LayoutReasoner
            from core.scene_analysis.scene_graph_engine import SceneGraphData
            return LayoutReasoner().validate_layout(SceneGraphData(**scene_graph_dict)).model_dump()

        layout_task = asyncio.create_task(run_layout())

        material_analysis_dict, layout_dict = await asyncio.gather(mat_task, layout_task)

        # Сохраняем все результаты в метаданные
        task.result["metadata"]["scene_graph"] = scene_graph_dict
        task.result["metadata"]["reflection_analysis"] = reflection_dict
        task.result["metadata"]["material_analysis"] = material_analysis_dict
        task.result["metadata"]["layout_analysis"] = layout_dict
        task.result["metadata"]["style_plan"] = style_plan_dict

        # 3. Маршрутизация на основе новых данных
        # Извлекаем интенсивность и действия из Transformation Intelligence
        intel = task.result["metadata"].get("intelligence", {})
        actions = intel.get("actions", [])

        # Если в TransformationIntelligence не было действий, добавим по дефолту
        if not actions:
            actions = [{"action": task.payload.intent or "full_redesign", "targets": [task.payload.params.get("object_type")] if task.payload.params.get("object_type") else [], "scope": "global"}]

        # 4. Построение плана последовательной трансформации (Sequential Plan)
        # Приоритеты: remove_object -> structural_cleanup -> replace_object -> recolor -> decor -> lighting -> style_harmonization
        action_priority = {
            "remove_object": 1,
            "structural_cleanup": 2,
            "replace_object": 3,
            "recolor_object": 4,
            "recolor": 4,
            "add_decor": 5,
            "improve_lighting": 6,
            "change_style": 7,
            "full_redesign": 8
        }

        sorted_actions = sorted(
            actions,
            key=lambda a: action_priority.get(a.get("action", "full_redesign"), 99)
        )

        task.result["metadata"]["sequential_plan"] = sorted_actions

        # 5. Улучшаем промпт на основе новой спецификации сцены (Evolution Phase 1)
        from core.router.scene_specification_builder import SceneSpecificationBuilder
        import uuid

        effective_style = task.payload.style or scene_style
        object_type = task.payload.params.get("object_type")
        style_neg = ", ".join(style_plan_dict.get("negative_prompts", []))
        raw_user_prompt = task.payload.prompt or ""

        # 1. Load session if session_id is available
        session = None
        session_id_str = task.result.get("metadata", {}).get("session_id")
        if session_id_str:
            from core.generation.session_manager import EditingSessionManager
            session = await EditingSessionManager.get_instance().get_session(uuid.UUID(session_id_str))

        # 2. Run ObjectTrackingEngine
        id_map = {}
        from core.config.manager import ConfigManager
        enable_tracking = ConfigManager.get_instance().get("vision.enable_tracking", True)
        if enable_tracking and session and objects_data:
            from core.router.object_tracking import ObjectTrackingEngine
            from core.router.scene_specification import SceneObject

            curr_scene_objects = []
            if session.active_graph and session.active_graph.nodes:
                for node in session.active_graph.nodes:
                    curr_scene_objects.append(SceneObject(
                        id=node.node_uuid,
                        object_type=node.type or node.label,
                        color=getattr(node, "color", None)
                    ))

            detected_objects = []
            for item in objects_data:
                detected_objects.append(SceneObject(
                    id=item.get("id") or str(uuid.uuid4()),
                    object_type=item.get("label") or "object",
                    color=item.get("color")
                ))

            tracker = ObjectTrackingEngine()
            matches = tracker.match_objects(curr_scene_objects, detected_objects)
            id_map = {m.target_id: m.source_id for m in matches}

        # 3. Build SceneSpecification
        scene_graph_dict = task.result["metadata"].get("scene_graph", {})
        if scene_graph_dict and "nodes" in scene_graph_dict and id_map:
            import copy
            scene_graph_dict = copy.deepcopy(scene_graph_dict)
            for node in scene_graph_dict.get("nodes", []):
                old_id = node.get("id")
                if old_id in id_map:
                    node["id"] = id_map[old_id]

        material_analysis_dict = task.result["metadata"].get("material_analysis", {})
        style_plan_dict = task.result["metadata"].get("style_plan", {})

        spec = SceneSpecificationBuilder.build_from_request(
            intent=task.payload.intent or "full_redesign",
            style_name=effective_style,
            custom_prompt=raw_user_prompt,
            room_type_str=analysis.room_type if analysis else None,
            object_type=object_type,
            scene_graph=scene_graph_dict,
            material_analysis=material_analysis_dict,
            style_plan=style_plan_dict
        )

        # 4. Project Scene using SceneProjectionEngine
        if session:
            requested_epoch = task.payload.generation_epoch
            if requested_epoch is not None and session.generation_epoch != requested_epoch:
                logger.warning(
                    f"[STALE_JOB_CANCELLED] requested_epoch: {requested_epoch}, "
                    f"session.generation_epoch: {session.generation_epoch}"
                )
                from core.exceptions.base import RoomAIException
                raise RoomAIException(
                    f"[STALE_JOB_CANCELLED] requested_epoch: {requested_epoch}, current: {session.generation_epoch}",
                    code="stale_rejected"
                )

            from core.router.projection_engine import SceneProjectionEngine
            from core.router.scene_specification import TargetScene
            commands_list = session.pending_operations
            active_index = session.scene_revision_id - 1

            cached_scene = None
            cached_index = None
            if session.target_scene_cache:
                try:
                    cached_scene = TargetScene(**session.target_scene_cache)
                    cached_index = session.target_scene_cache_index
                except Exception:
                    pass

            target_scene = SceneProjectionEngine.project(
                spec.current_scene,
                commands_list,
                active_index,
                cached_scene=cached_scene,
                cached_index=cached_index
            )
            spec.target_scene = target_scene

            # Сохраняем спроецированное состояние обратно в кэш сессии
            session.target_scene_cache = target_scene.model_dump()
            session.target_scene_cache_index = active_index

            # Сохраняем сессию с обновленным кэшем
            from core.database.session import AsyncSessionLocal
            from core.database.repositories.session_repository import SessionRepository
            async with AsyncSessionLocal() as db:
                repo = SessionRepository(db)
                db_session = await repo.get(session.session_id)
                if db_session:
                    session.session_version = db_session.session_version
                    await repo.update(session)

        task.result["metadata"]["scene_specification"] = spec.model_dump()

        # 5. Calculate diffs using DeltaEngine
        from core.router.delta_engine import DeltaEngine
        delta = DeltaEngine.calculate(spec.current_scene, spec.target_scene, spec)

        # ВАЖНО: enhanced_prompt больше не строится здесь.
        # PromptComposer.compose() вызывается в generation_stage.py
        # как единый источник финального промпта.
        task.result["metadata"]["enhanced_prompt"] = raw_user_prompt or ""

        # Режим отладки PROMPT_TRACE
        from core.config.manager import ConfigManager
        if str(ConfigManager.get_instance().get("prompt.trace", "false")).lower() == "true":
            logger.info(
                f"\n"
                f"========================================\n"
                f"PROMPT TRACE START\n"
                f"RAW USER PROMPT:\n"
                f"{raw_user_prompt}\n\n"
                f"STYLE PLAN (style_name):\n"
                f"{(style_plan_dict or {}).get('style_name', 'N/A')}\n\n"
                f"AFTER STYLE REASONING:\n"
                f"{(style_plan_dict or {}).get('style_name', 'N/A')}\n\n"
                f"ROOM TYPE:\n"
                f"{analysis.room_type if analysis else 'N/A'}\n\n"
                f"FINAL PROVIDER PROMPT:\n"
                f"Will be generated in generation_stage by PromptComposer.compose()\n"
                f"PROMPT TRACE END\n"
                f"========================================"
            )

        # Записываем негативные промпты
        if style_neg:
            if task.payload.negative_prompt:
                task.payload.negative_prompt = f"{task.payload.negative_prompt}, {style_neg}"
            else:
                task.payload.negative_prompt = style_neg
