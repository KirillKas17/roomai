# RoomAI Full Codebase Graph Audit

## 1. ПОЛНЫЙ СПИСОК PY ФАЙЛОВ

| File Path | Size (Bytes) | Classes | Functions | Imported By | Imports |
| :--- | :--- | :--- | :--- | :--- | :--- |
| alembic/env.py | 2914 | 0 | 4 | alembic/versions/b94335018756_initial_schema.py, alembic/env.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| alembic/versions/b94335018756_initial_schema.py | 3020 | 0 | 2 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | alembic/versions/b94335018756_initial_schema.py, alembic/env.py |
| api/__init__.py | 0 | 0 | 0 | None | None |
| api/dto/__init__.py | 0 | 0 | 0 | None | None |
| api/dto/mobile.py | 709 | 3 | 0 | api/routes/mobile.py | None |
| api/dto/models.py | 6641 | 21 | 0 | core/product_intelligence/learning.py, tests/core/test_prompt_refactor.py, core/scene_analysis/analyzer.py | None |
| api/dto/products.py | 3665 | 11 | 0 | tests/test_rpil.py, api/routes/products.py | None |
| api/middleware/geometry_validation.py | 3280 | 1 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| api/middleware/telemetry.py | 1322 | 1 | 1 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/knowledge/knowledge_base.py, core/router/renderers/base.py, core/observability/structured_logger.py |
| api/middleware/yc_hardening.py | 5797 | 1 | 3 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| api/routes/__init__.py | 0 | 0 | 0 | tests/api/test_vision_routes.py, main.py | None |
| api/routes/debug.py | 7925 | 1 | 2 | tests/api/test_vision_routes.py, main.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| api/routes/health.py | 150 | 0 | 1 | tests/api/test_vision_routes.py, main.py | None |
| api/routes/logs.py | 1002 | 0 | 3 | tests/api/test_vision_routes.py, main.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| api/routes/mobile.py | 8960 | 0 | 7 | api/routes/mobile.py, tests/api/test_vision_routes.py, main.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| api/routes/product_discovery.py | 3068 | 3 | 2 | tests/api/test_vision_routes.py, main.py | core/vision/masking/service.py, core/generation/image_processing/service.py, core/router/service.py |
| api/routes/products.py | 10845 | 0 | 6 | tests/test_rpil.py, api/routes/products.py, tests/api/test_vision_routes.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, validate_prompt_composer.py |
| api/routes/projects.py | 2258 | 0 | 4 | tests/api/test_vision_routes.py, main.py | scratch_list_models.py, api/dto/models.py, scratch_test_hf_all_models.py |
| api/routes/sessions.py | 27625 | 6 | 16 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| api/routes/system.py | 1958 | 0 | 2 | scripts/enrichment_audit.py, validate_prompt_composer.py, scripts/run_validation.py | core/generation/session_manager.py, core/queue/heartbeat_manager.py, core/observability/metrics_registry.py |
| api/routes/tasks.py | 17471 | 1 | 12 | api/routes/sessions.py, tests/test_long_session_stabilization.py, main.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, core/knowledge/knowledge_base.py |
| api/routes/upload.py | 5908 | 1 | 5 | tests/api/test_vision_routes.py, main.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| api/routes/versions.py | 1332 | 0 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | scratch_list_models.py, core/vision/masking/service.py, core/generation/image_processing/service.py |
| api/routes/vision.py | 16016 | 0 | 11 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| audit_design_intelligence.py | 9471 | 0 | 3 | None | scripts/runtime_validator.py, providers/provider_runtime.py, scripts/run_runtime_validation.py |
| audit_direct_providers.py | 6656 | 0 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| audit_full.py | 4984 | 0 | 1 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, validate_prompt_composer.py |
| audit_ic_light_standalone.py | 3324 | 0 | 3 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| audit_part1.py | 3053 | 0 | 0 | None | core/generation/session_manager.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| audit_phase12.py | 11879 | 0 | 7 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| audit_steps_2_4.py | 12323 | 0 | 7 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| benchmark_providers.py | 14160 | 0 | 5 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| compare_styles.py | 2541 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/cache/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/cache/service.py | 1234 | 1 | 5 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, core/product_discovery/__init__.py | scripts/runtime_validator.py, core/logging/logger.py, providers/provider_runtime.py |
| core/config/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/config/loader.py | 1277 | 1 | 4 | providers/vision/segmentation_provider.py, tests/validation/test_modern_generation.py, scratch_extract_routing.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| core/config/manager.py | 3305 | 2 | 6 | core/database/repositories/session_repository.py, scratch_extract_routing.py, core/queue/celery_app.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/critic/__init__.py | 26 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/critic/artifact_critic.py | 5001 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/critic/reroll_orchestrator.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/critic/design_critic.py | 2577 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/critic/reroll_orchestrator.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/critic/geometry_critic.py | 4300 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/critic/reroll_orchestrator.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/critic/lighting_critic.py | 5019 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/critic/reroll_orchestrator.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/critic/object_critic.py | 5838 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/critic/reroll_orchestrator.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/critic/reroll_orchestrator.py | 11438 | 2 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/database/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/database/models.py | 6014 | 10 | 0 | core/product_intelligence/learning.py, tests/core/test_prompt_refactor.py, core/product_intelligence/catalog.py | None |
| core/database/repositories/checkpoint_repository.py | 1736 | 1 | 5 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | scratch_list_models.py, core/database/models.py, scratch_test_hf_all_models.py |
| core/database/repositories/event_repository.py | 950 | 1 | 3 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | scratch_list_models.py, core/database/models.py, scratch_test_hf_all_models.py |
| core/database/repositories/product_repository.py | 7492 | 1 | 13 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | scratch_list_models.py, core/logging/logger.py, core/observability/structured_logger.py |
| core/database/repositories/session_repository.py | 15528 | 4 | 27 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | core/generation/session_manager.py, core/queue/heartbeat_manager.py, scratch_test_hf_all_models.py |
| core/database/repository.py | 2878 | 1 | 6 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | scratch_list_models.py, core/database/models.py, scratch_test_hf_all_models.py |
| core/database/session.py | 2240 | 0 | 2 | scratch_test_hf_inpaint.py, core/generation/session_manager.py, api/routes/upload.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| core/database/version_repository.py | 3678 | 1 | 7 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | scratch_list_models.py, core/database/models.py, scratch_test_hf_all_models.py |
| core/design_reasoning/layout_reasoner.py | 9279 | 2 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/pipeline/stages/prompt_parse.py | core/scene_analysis/scene_graph_engine.py |
| core/design_reasoning/semantic_style_reasoner.py | 23568 | 2 | 3 | scratch_extract_routing.py, validate_prompt_composer.py, scripts/run_prompt_quality_audit.py | core/logging/logger.py, providers/provider_registry.py, core/config/loader.py |
| core/events/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/events/dispatcher.py | 2583 | 3 | 6 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/events/event_bus.py |
| core/events/event_bus.py | 10789 | 5 | 26 | core/utils/translator.py, api/routes/sessions.py, scratch_extract_routing.py | core/logging/logger.py, core/config/loader.py, core/database/repositories/event_repository.py |
| core/exceptions/__init__.py | 0 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/exceptions/base.py | 2391 | 8 | 8 | scratch_test_hf_all_models.py, core/product_intelligence/catalog.py, providers/storage/s3_provider.py | None |
| core/generation/__init__.py | 0 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/generation/execution_planner.py | 7839 | 6 | 16 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/logging/logger.py, core/observability/structured_logger.py, core/generation/profile_manager.py |
| core/generation/gpu_runtime_state.py | 1154 | 1 | 4 | scripts/run_validation.py, core/pipeline/routing/scheduler.py, core/observability/structured_logger.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/generation/gpu_scheduler.py | 5372 | 1 | 7 | scratch_test_hf_inpaint.py, core/generation/inference_reservation.py, api/routes/upload.py | core/logging/logger.py, scripts/runtime_validator.py, providers/provider_runtime.py |
| core/generation/image_processing/mask_processor.py | 15154 | 1 | 15 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/generation/image_processing/service.py | 843 | 1 | 2 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/generation/incremental_engine.py | 3129 | 1 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repository.py, core/database/repositories/session_repository.py, core/scene_analysis/scene_graph_validator.py |
| core/generation/inference_reservation.py | 941 | 1 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/gpu_scheduler.py, core/observability/structured_logger.py, core/logging/logger.py |
| core/generation/lifecycle_manager.py | 13294 | 1 | 13 | scratch_test_hf_inpaint.py, core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py | core/observability/structured_logger.py, core/observability/metrics_registry.py, core/scene_analysis/scene_object_registry.py |
| core/generation/model_manager.py | 8966 | 1 | 10 | scratch_test_hf_inpaint.py, core/database/repositories/session_repository.py, api/routes/upload.py | core/logging/logger.py, core/generation/lifecycle_manager.py, tests/providers/test_diffusers_provider.py |
| core/generation/operations.py | 9325 | 6 | 19 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/generation/presets.py | 523 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/generation/profile_manager.py | 3354 | 2 | 4 | scratch_test_hf_inpaint.py, core/database/repositories/session_repository.py, api/routes/upload.py | core/logging/logger.py, core/observability/structured_logger.py, core/config/loader.py |
| core/generation/runtime_cache.py | 3143 | 1 | 10 | scripts/run_validation.py, core/pipeline/routing/scheduler.py, core/observability/structured_logger.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/generation/session_manager.py | 12134 | 3 | 16 | scratch_test_hf_inpaint.py, core/database/repositories/session_repository.py, api/routes/upload.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/generation/vram_orchestrator.py | 5898 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/observability/structured_logger.py, tests/core/test_model_manager_runtime.py, core/pipeline/runtime_job_graph.py |
| core/generation/vram_stabilizer.py | 5743 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/observability/structured_logger.py, tests/core/test_model_manager_runtime.py, core/pipeline/runtime_job_graph.py |
| core/knowledge/concept_normalizer.py | 3085 | 1 | 4 | core/utils/translator.py, core/product_intelligence/catalog.py, scratch_extract_routing.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/knowledge/knowledge_base.py | 2030 | 1 | 6 | providers/vision/segmentation_provider.py, api/routes/upload.py, scratch_extract_routing.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/knowledge/knowledge_enricher.py | 3024 | 1 | 4 | scripts/enrichment_audit.py, scratch_extract_routing.py, scripts/run_prompt_quality_audit.py | core/logging/logger.py, core/knowledge/knowledge_base.py, core/observability/structured_logger.py |
| core/knowledge/scene_dominance_engine.py | 11187 | 1 | 9 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/knowledge/semantic_deduplicator.py | 3549 | 1 | 8 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/knowledge/semantic_hierarchy_engine.py | 5574 | 1 | 4 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/logging/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/observability/structured_logger.py | None |
| core/logging/logger.py | 872 | 0 | 2 | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py | api/routes/system.py |
| core/materials/material_reasoner.py | 3286 | 2 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/pipeline/stages/prompt_parse.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/observability/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/observability/metrics.py | 3888 | 1 | 10 | scratch_extract_routing.py, core/observability/metrics_registry.py, scripts/run_prompt_quality_audit.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/observability/metrics_registry.py | 3503 | 1 | 11 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | scripts/runtime_validator.py, providers/provider_runtime.py, scripts/run_runtime_validation.py |
| core/observability/runtime_telemetry.py | 2346 | 1 | 2 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scratch_extract_routing.py | core/observability/metrics_registry.py, scratch_test_hf_all_models.py, tests/core/test_model_manager_runtime.py |
| core/observability/structured_logger.py | 2537 | 2 | 7 | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| core/observability/tracing_runtime.py | 1852 | 2 | 6 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scratch_extract_routing.py | core/logging/logger.py, scripts/runtime_validator.py, providers/provider_runtime.py |
| core/pipeline/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/pipeline/context.py | 1273 | 1 | 2 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, tests/core/test_prompt_refactor.py | core/generation/session_manager.py, core/queue/heartbeat_manager.py, core/observability/structured_logger.py |
| core/pipeline/crash_recovery.py | 5029 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | scratch_list_models.py, core/logging/logger.py, core/database/repository.py |
| core/pipeline/executor.py | 12394 | 1 | 3 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/database/repositories/session_repository.py, core/knowledge/knowledge_base.py, core/observability/structured_logger.py |
| core/pipeline/routing/contracts.py | 4413 | 5 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/pipeline/routing/observability.py | 1947 | 1 | 4 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | scripts/runtime_validator.py, core/logging/logger.py, providers/provider_runtime.py |
| core/pipeline/routing/policy_engine.py | 2871 | 1 | 7 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| core/pipeline/routing/scheduler.py | 2821 | 1 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | scripts/runtime_validator.py, core/logging/logger.py, providers/provider_runtime.py |
| core/pipeline/routing/simulator.py | 3101 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/logging/logger.py, core/observability/structured_logger.py, core/pipeline/routing/policy_engine.py |
| core/pipeline/runtime_job_graph.py | 5604 | 3 | 12 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scratch_extract_routing.py | core/logging/logger.py, scratch_list_models.py, core/observability/structured_logger.py |
| core/pipeline/stages/__init__.py | 1386 | 0 | 1 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | core/knowledge/knowledge_base.py, core/router/renderers/base.py, scratch_test_hf_all_models.py |
| core/pipeline/stages/base.py | 297 | 1 | 1 | providers/vision/segmentation_provider.py, api/routes/upload.py, scratch_extract_routing.py | scratch_list_models.py, scratch_test_hf_all_models.py, core/database/models.py |
| core/pipeline/stages/complete.py | 374 | 1 | 1 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | providers/llm/base.py, scratch_list_models.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/create_version.py | 1726 | 1 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/knowledge/knowledge_base.py, core/router/renderers/base.py, scratch_test_hf_all_models.py |
| core/pipeline/stages/generation_stage.py | 76183 | 2 | 13 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/mask_prepare.py | 15615 | 1 | 4 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/postprocess.py | 1294 | 1 | 1 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/prepare_depth.py | 1600 | 1 | 1 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/preprocess.py | 3904 | 1 | 1 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | providers/llm/base.py, scratch_list_models.py, core/utils/translator.py |
| core/pipeline/stages/production_safety.py | 7896 | 4 | 10 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/prompt_parse.py | 13957 | 1 | 1 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, core/knowledge/knowledge_base.py |
| core/pipeline/stages/save_results.py | 1377 | 1 | 1 | core/utils/translator.py, core/pipeline/executor.py, scratch_extract_routing.py | providers/llm/base.py, scratch_list_models.py, core/knowledge/knowledge_base.py |
| core/product_discovery/__init__.py | 293 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/vision/masking/service.py, core/generation/image_processing/service.py, core/router/service.py |
| core/product_discovery/catalog.py | 2740 | 3 | 0 | core/utils/translator.py, tests/test_end_to_end_loop.py, scratch_extract_routing.py | None |
| core/product_discovery/connectors.py | 3765 | 3 | 18 | core/utils/translator.py, scratch_extract_routing.py, scripts/test_product_discovery.py | core/product_intelligence/interfaces.py, core/product_discovery/interfaces.py |
| core/product_discovery/image_processor.py | 3021 | 1 | 3 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | None |
| core/product_discovery/interfaces.py | 1801 | 3 | 5 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, core/product_discovery/__init__.py | None |
| core/product_discovery/service.py | 3363 | 1 | 4 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, core/product_discovery/__init__.py | core/product_intelligence/interfaces.py, core/product_discovery/image_processor.py, core/product_discovery/interfaces.py |
| core/product_intelligence/__init__.py | 1417 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/generation/session_manager.py, core/queue/heartbeat_manager.py, core/product_intelligence/learning.py |
| core/product_intelligence/catalog.py | 18178 | 4 | 14 | core/utils/translator.py, tests/test_end_to_end_loop.py, scratch_extract_routing.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| core/product_intelligence/composition.py | 6500 | 0 | 1 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | core/logging/logger.py, core/product_intelligence/ranking_v2.py, core/observability/structured_logger.py |
| core/product_intelligence/interfaces.py | 760 | 2 | 3 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, core/product_discovery/__init__.py | None |
| core/product_intelligence/learning.py | 7522 | 1 | 9 | core/utils/translator.py, scratch_extract_routing.py, tests/test_rpil.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/product_intelligence/manager.py | 6633 | 1 | 12 | core/database/repositories/session_repository.py, scratch_extract_routing.py, core/queue/celery_app.py | core/logging/logger.py, core/product_intelligence/catalog.py, core/product_intelligence/visual_matching.py |
| core/product_intelligence/matching.py | 14800 | 2 | 7 | core/utils/translator.py, scratch_extract_routing.py, tests/test_rpil.py | core/logging/logger.py, core/product_intelligence/ranking_v2.py, core/observability/structured_logger.py |
| core/product_intelligence/ranking.py | 10876 | 1 | 7 | core/utils/translator.py, scratch_extract_routing.py, core/product_intelligence/matching.py | scratch_list_models.py, core/logging/logger.py, core/observability/structured_logger.py |
| core/product_intelligence/ranking_v2.py | 34457 | 13 | 41 | core/utils/translator.py, scratch_extract_routing.py, core/product_intelligence/matching.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/product_intelligence/revenue.py | 2223 | 0 | 2 | core/utils/translator.py, scratch_extract_routing.py, tests/test_rpil.py | core/logging/logger.py, core/observability/structured_logger.py, core/database/repositories/product_repository.py |
| core/product_intelligence/style.py | 3530 | 0 | 1 | core/utils/translator.py, scratch_extract_routing.py, tests/test_rpil.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/product_intelligence/visual_matching.py | 14116 | 1 | 19 | core/utils/translator.py, scratch_extract_routing.py, core/product_intelligence/matching.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| core/providers/__init__.py | 1141 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/providers/openrouter_design_reasoner.py, core/providers/openai_design_reasoner.py, core/providers/claude_design_reasoner.py |
| core/providers/claude_design_reasoner.py | 1409 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/providers/design_reasoner_provider.py |
| core/providers/design_reasoner_provider.py | 1990 | 2 | 3 | scratch_extract_routing.py, core/providers/openai_design_reasoner.py, scripts/validate_design_brain.py | None |
| core/providers/gemini_design_reasoner.py | 1397 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/providers/design_reasoner_provider.py |
| core/providers/health_manager.py | 3206 | 1 | 6 | core/database/repositories/session_repository.py, scratch_extract_routing.py, core/queue/celery_app.py | scripts/runtime_validator.py, core/logging/logger.py, providers/provider_runtime.py |
| core/providers/ollama_design_reasoner.py | 11846 | 1 | 13 | scripts/enrichment_audit.py, scratch_extract_routing.py, scripts/run_validation.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/providers/openai_design_reasoner.py | 1437 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/providers/design_reasoner_provider.py |
| core/providers/openrouter_design_reasoner.py | 1430 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/providers/design_reasoner_provider.py |
| core/providers/registry.py | 1950 | 2 | 6 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/queue/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/queue/base.py | 521 | 1 | 3 | providers/vision/segmentation_provider.py, api/routes/upload.py, scratch_extract_routing.py | scratch_list_models.py, core/database/models.py, scratch_test_hf_all_models.py |
| core/queue/celery_app.py | 6974 | 0 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/queue/celery_app.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py |
| core/queue/celery_queue.py | 1920 | 1 | 4 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/logging/logger.py, providers/llm/base.py, scratch_list_models.py |
| core/queue/distributed_executor.py | 1469 | 1 | 2 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/logging/logger.py, scratch_list_models.py, core/pipeline/executor.py |
| core/queue/heartbeat_manager.py | 2099 | 1 | 4 | core/database/repositories/session_repository.py, scratch_extract_routing.py, core/queue/celery_app.py | core/logging/logger.py, core/observability/structured_logger.py, core/queue/task_claiming.py |
| core/queue/manager.py | 11861 | 1 | 8 | core/database/repositories/session_repository.py, scratch_extract_routing.py, core/queue/celery_app.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, core/knowledge/knowledge_base.py |
| core/queue/task_claiming.py | 6319 | 1 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/queue/heartbeat_manager.py | scratch_list_models.py, core/logging/logger.py, core/database/repository.py |
| core/queue/worker_pool.py | 1594 | 1 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/logging/logger.py, scratch_list_models.py, core/observability/structured_logger.py |
| core/queue/worker_runtime.py | 3932 | 1 | 4 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/queue/heartbeat_manager.py |
| core/router/__init__.py | 433 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/router/intent_expansion_layer.py, core/router/prompt_composer.py, validate_prompt_composer.py |
| core/router/auto_prompt_builder.py | 2671 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/pipeline/stages/prompt_parse.py | None |
| core/router/commands.py | 9469 | 10 | 21 | core/utils/translator.py, api/routes/sessions.py, scratch_extract_routing.py | core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/delta_engine.py | 8874 | 6 | 1 | scratch_extract_routing.py, core/router/renderers/base.py, scripts/run_prompt_quality_audit.py | core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/design_llm_brain.py | 2647 | 1 | 5 | core/utils/translator.py, scratch_extract_routing.py, scripts/run_validation.py | core/logging/logger.py, providers/provider_registry.py, core/config/loader.py |
| core/router/intent_expansion_layer.py | 15883 | 4 | 8 | scratch_test_hf_inpaint.py, scripts/enrichment_audit.py, api/routes/upload.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/router/intent_router.py | 3218 | 3 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/pipeline/stages/prepare_depth.py | None |
| core/router/model_router.py | 1003 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, core/knowledge/knowledge_base.py, core/exceptions/base.py |
| core/router/object_tracking.py | 8970 | 3 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/pipeline/stages/prompt_parse.py | core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/presets.py | 2743 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, validate_prompt_composer.py | core/design_reasoning/semantic_style_reasoner.py |
| core/router/projection_engine.py | 2120 | 1 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/router/commands.py, core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/prompt_composer.py | 18896 | 1 | 7 | scripts/run_validation.py, core/observability/structured_logger.py, scripts/validate_design_brain.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/router/prompt_templates.py | 528 | 0 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/router/renderers/__init__.py | 481 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, core/knowledge/knowledge_base.py, core/exceptions/base.py |
| core/router/renderers/base.py | 299 | 1 | 1 | providers/vision/segmentation_provider.py, api/routes/upload.py, scratch_extract_routing.py | core/router/delta_engine.py |
| core/router/renderers/flux.py | 6339 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, core/knowledge/knowledge_base.py, core/exceptions/base.py |
| core/router/renderers/gpt.py | 5964 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, core/knowledge/knowledge_base.py, core/exceptions/base.py |
| core/router/renderers/imagen.py | 4941 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, core/knowledge/knowledge_base.py, core/exceptions/base.py |
| core/router/renderers/legacy.py | 6007 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| core/router/renderers/sdxl.py | 4524 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | providers/llm/base.py, core/knowledge/knowledge_base.py, core/exceptions/base.py |
| core/router/room_program.py | 5317 | 2 | 2 | core/utils/translator.py, scratch_extract_routing.py, validate_prompt_composer.py | core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/scene_aware_prompt_augmenter.py | 4331 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/router/intent_expansion_layer.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/router/scene_specification.py | 5256 | 19 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/router/scene_specification_builder.py | 5446 | 1 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/router/style_profile.py, core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/service.py | 1550 | 2 | 3 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, core/product_discovery/__init__.py | providers/llm/base.py, core/logging/logger.py, scratch_list_models.py |
| core/router/style_profile.py | 12995 | 1 | 1 | core/utils/translator.py, scratch_extract_routing.py, validate_prompt_composer.py | core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/router/video_specification.py | 2242 | 2 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/router/scene_specification.py, core/router/scene_specification_builder.py |
| core/runtime/lifecycle_manager.py | 68 | 0 | 0 | scripts/run_validation.py, core/pipeline/routing/scheduler.py, core/observability/structured_logger.py | core/generation/lifecycle_manager.py, core/runtime/lifecycle_manager.py |
| core/runtime/mobile_sync.py | 4920 | 1 | 4 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scratch_extract_routing.py | core/logging/logger.py, core/generation/session_manager.py, core/scene_analysis/scene_graph_validator.py |
| core/scene_analysis/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/scene_analysis/analyzer.py | 3869 | 1 | 3 | core/utils/translator.py, api/routes/vision.py, scratch_extract_routing.py | core/logging/logger.py, scratch_list_models.py, core/scene_analysis/scene_graph_validator.py |
| core/scene_analysis/reference_analyzer.py | 2596 | 1 | 2 | core/utils/translator.py, api/routes/vision.py, scratch_extract_routing.py | core/scene_analysis/reference_analyzer.py, core/observability/structured_logger.py, core/logging/logger.py |
| core/scene_analysis/reflection_detector.py | 3517 | 2 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/scene_analysis/scene_classifier_provider.py | 3517 | 1 | 5 | scratch_extract_routing.py, audit_steps_2_4.py, core/queue/celery_app.py | core/database/repositories/session_repository.py, core/scene_analysis/scene_inference.py, validate_prompt_composer.py |
| core/scene_analysis/scene_graph.py | 7059 | 8 | 3 | core/database/repositories/session_repository.py, core/generation/session_manager.py, scratch_extract_routing.py | core/scene_analysis/scene_inference.py, core/observability/structured_logger.py, core/observability/metrics_registry.py |
| core/scene_analysis/scene_graph_engine.py | 7445 | 3 | 4 | core/database/repositories/session_repository.py, core/generation/session_manager.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/scene_analysis/scene_graph_validator.py | 2142 | 1 | 1 | core/database/repositories/session_repository.py, core/generation/session_manager.py, api/routes/upload.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/scene_analysis/scene_inference.py | 7426 | 0 | 7 | core/utils/translator.py, providers/vision/style_provider.py, scratch_extract_routing.py | None |
| core/scene_analysis/scene_object_registry.py | 5406 | 2 | 5 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/logging/logger.py, core/observability/structured_logger.py |
| core/scene_analysis/structural_detector.py | 3077 | 1 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/pipeline/stages/mask_prepare.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/scene_analysis/transformation_intelligence.py | 30746 | 4 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/security/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/security/validator.py | 3422 | 1 | 3 | core/utils/translator.py, api/routes/vision.py, api/routes/upload.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| core/storage/__init__.py | 0 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| core/storage/artifact_lifecycle.py | 6208 | 1 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/storage/artifact_registry.py | 2123 | 1 | 6 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/logging/logger.py, scratch_list_models.py, core/observability/structured_logger.py |
| core/storage/asset_manager.py | 10064 | 1 | 19 | core/database/repositories/session_repository.py, api/routes/upload.py, scratch_extract_routing.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| core/storage/asset_storage_adapter.py | 18096 | 4 | 33 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| core/storage/garbage_collector.py | 5759 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| core/storage/service.py | 2400 | 1 | 9 | scratch_extract_routing.py, scripts/run_prompt_quality_audit.py, core/product_discovery/__init__.py | core/database/repositories/session_repository.py, core/knowledge/knowledge_base.py, validate_prompt_composer.py |
| core/utils/translator.py | 12246 | 1 | 3 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| core/versioning/__init__.py | 0 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/versioning/service.py | 2653 | 1 | 5 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/logging/logger.py, scratch_list_models.py, core/scene_analysis/scene_graph_validator.py |
| core/vision/__init__.py | 0 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| core/vision/masking/service.py | 1007 | 1 | 2 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| developer_debug_visualizer.py | 4955 | 1 | 1 | tests/validation/test_reasoning_engine.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| main.py | 17974 | 0 | 8 | tests/test_end_to_end_loop.py, tests/api/test_health.py, tests/test_mobile_api.py | providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py, core/router/renderers/base.py |
| migration_manager.py | 827 | 1 | 1 | scratch_test_hf_inpaint.py, core/database/repositories/session_repository.py, api/routes/upload.py | scratch_list_models.py, core/logging/logger.py, core/observability/structured_logger.py |
| providers/__init__.py | 0 | 0 | 0 | None | None |
| providers/generation/__init__.py | 0 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | None |
| providers/generation/base.py | 972 | 1 | 6 | scratch_test_hf_inpaint.py, providers/vision/segmentation_provider.py, api/routes/upload.py | None |
| providers/generation/controlnet_provider.py | 3538 | 1 | 4 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/diffusers_provider.py | 4932 | 1 | 5 | scratch_test_hf_inpaint.py, api/routes/upload.py, providers/generation/sdxl_inpaint_provider.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/external_api_provider.py | 2391 | 1 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/fal_provider.py | 11306 | 1 | 9 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/flux_provider.py | 1116 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | providers/generation/huggingface_provider.py |
| providers/generation/horde_provider.py | 10741 | 1 | 13 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| providers/generation/huggingface_provider.py | 9847 | 1 | 11 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/ic_light_provider.py | 5603 | 1 | 5 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/structured_logger.py |
| providers/generation/juggernaut_provider.py | 1076 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | providers/generation/diffusers_provider.py, tests/providers/test_diffusers_provider.py |
| providers/generation/local_basic_provider.py | 3007 | 1 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/openrouter_provider.py | 6106 | 1 | 9 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/generation/realvis_provider.py | 1014 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | providers/generation/diffusers_provider.py, tests/providers/test_diffusers_provider.py |
| providers/generation/sdxl_inpaint_provider.py | 1033 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/queue/celery_app.py | providers/generation/diffusers_provider.py, tests/providers/test_diffusers_provider.py |
| providers/llm/__init__.py | 0 | 0 | 0 | None | None |
| providers/llm/base.py | 417 | 1 | 2 | providers/vision/segmentation_provider.py, api/routes/upload.py, core/scene_analysis/scene_classifier_provider.py | None |
| providers/llm/fallback_provider.py | 4323 | 1 | 3 | core/queue/celery_app.py, tests/conftest.py, scripts/run_production_audit.py | core/knowledge/knowledge_base.py, core/observability/structured_logger.py, core/router/renderers/base.py |
| providers/llm/ollama_provider.py | 1230 | 1 | 3 | scripts/run_runtime_validation.py, core/queue/celery_app.py, tests/conftest.py | core/logging/logger.py, providers/llm/base.py, core/knowledge/knowledge_base.py |
| providers/llm/openrouter_provider.py | 2376 | 1 | 3 | core/queue/celery_app.py, tests/conftest.py, tests/providers/test_health_and_openrouter.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/provider_registry.py | 1468 | 1 | 7 | tests/validation/test_modern_generation.py, scratch_extract_routing.py, audit_steps_2_4.py | core/logging/logger.py, core/observability/structured_logger.py, providers/provider_runtime.py |
| providers/provider_runtime.py | 3277 | 2 | 12 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scripts/run_validation.py | core/logging/logger.py, core/observability/structured_logger.py |
| providers/storage/__init__.py | 0 | 0 | 0 | None | None |
| providers/storage/base.py | 682 | 1 | 4 | providers/vision/segmentation_provider.py, api/routes/upload.py, core/scene_analysis/scene_classifier_provider.py | None |
| providers/storage/local_provider.py | 1856 | 1 | 6 | providers/storage/s3_provider.py, tests/providers/test_storage_providers.py | core/database/repositories/session_repository.py, core/knowledge/knowledge_base.py, validate_prompt_composer.py |
| providers/storage/s3_provider.py | 4822 | 1 | 5 | tests/providers/test_storage_providers.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| providers/vision/__init__.py | 0 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | None |
| providers/vision/base.py | 450 | 1 | 2 | scratch_test_hf_inpaint.py, providers/vision/segmentation_provider.py, api/routes/upload.py | None |
| providers/vision/depth_provider.py | 4798 | 1 | 7 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/vision/object_detection/yolo_provider.py | 4288 | 1 | 5 | scratch_test_hf_inpaint.py, api/routes/upload.py, core/scene_analysis/scene_classifier_provider.py | core/logging/logger.py, core/observability/structured_logger.py, core/generation/runtime_cache.py |
| providers/vision/sam_provider.py | 12693 | 1 | 11 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/vision/scene_classifier_provider.py | 82 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | providers/vision/scene_classifier_provider.py, core/scene_analysis/scene_classifier_provider.py |
| providers/vision/segmentation_provider.py | 7813 | 1 | 7 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| providers/vision/style_provider.py | 1341 | 1 | 4 | scratch_test_hf_inpaint.py, api/routes/upload.py, audit_steps_2_4.py | providers/llm/base.py, core/logging/logger.py, core/scene_analysis/scene_inference.py |
| run_audit.py | 2110 | 0 | 0 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, validate_prompt_composer.py |
| run_end_to_end.py | 3981 | 0 | 1 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, validate_prompt_composer.py |
| scratch_analyze_generation_stage.py | 655 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| scratch_check_gpu.py | 310 | 0 | 0 | None | None |
| scratch_check_tables.py | 645 | 0 | 2 | None | scratch_list_models.py, core/database/models.py, scratch_test_hf_all_models.py |
| scratch_extract_reroll_generation_stage.py | 420 | 0 | 0 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | None |
| scratch_extract_routing.py | 613 | 0 | 0 | None | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| scratch_extract_routing2.py | 249 | 0 | 0 | None | None |
| scratch_find_calls.py | 726 | 0 | 1 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scratch_find_compositor.py | 680 | 0 | 1 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scratch_find_reroll_calls.py | 760 | 0 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scratch_find_variants.py | 198 | 0 | 0 | None | None |
| scratch_list_models.py | 868 | 0 | 0 | core/product_intelligence/learning.py, tests/core/test_prompt_refactor.py, core/scene_analysis/analyzer.py | None |
| scratch_openrouter_audit.py | 3218 | 0 | 0 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scratch_populate_catalog.py | 8510 | 0 | 1 | tests/test_end_to_end_loop.py, tests/test_rpil.py, scratch_populate_catalog.py | core/logging/logger.py, core/generation/lifecycle_manager.py, core/generation/session_manager.py |
| scratch_run_forensic_investigation.py | 5807 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scratch_simulate_prompt.py | 1568 | 0 | 0 | None | validate_prompt_composer.py, core/generation/presets.py, core/router/scene_aware_prompt_augmenter.py |
| scratch_simulate_segformer_unload.py | 1008 | 0 | 1 | None | scripts/runtime_validator.py, providers/provider_runtime.py, scripts/run_runtime_validation.py |
| scratch_smoke_test.py | 6221 | 0 | 2 | None | core/generation/session_manager.py, core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py |
| scratch_test_fal.py | 3054 | 0 | 0 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scratch_test_hf.py | 1469 | 0 | 0 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| scratch_test_hf_all_models.py | 3781 | 0 | 1 | core/product_intelligence/learning.py, tests/core/test_prompt_refactor.py, core/scene_analysis/analyzer.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| scratch_test_hf_inpaint.py | 2056 | 0 | 0 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| scratch_test_hf_t2i.py | 1268 | 0 | 0 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scratch_test_openrouter.py | 987 | 0 | 0 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scratch_test_or_image.py | 1067 | 0 | 0 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/ai_selftest.py | 1956 | 0 | 1 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, scratch_test_hf_all_models.py |
| scripts/check_environment.py | 517 | 0 | 1 | None | api/routes/system.py |
| scripts/compile_final_report.py | 11398 | 0 | 0 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/compile_prompt_report.py | 9578 | 0 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/debug_network.py | 926 | 0 | 1 | None | None |
| scripts/enrichment_audit.py | 2989 | 0 | 1 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/gpu_debug.py | 1334 | 0 | 1 | None | api/routes/system.py |
| scripts/init_project.py | 451 | 0 | 1 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/migrate_db.py | 501 | 0 | 1 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, scratch_test_hf_all_models.py |
| scripts/model_audit.py | 4119 | 0 | 2 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/phase153_validation.py | 4699 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/phase154_benchmark.py | 12880 | 0 | 2 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/phase166_validation.py | 3788 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/phase16_test.py | 1280 | 0 | 1 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/phase17_validation.py | 2696 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/phase18_validation.py | 2291 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/quick_audit.py | 1189 | 0 | 2 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/quick_test.py | 1267 | 0 | 1 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/reset_data.py | 600 | 0 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/run_intent_audit.py | 12756 | 0 | 2 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| scripts/run_production_audit.py | 10229 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py |
| scripts/run_prompt_quality_audit.py | 23008 | 0 | 1 | None | core/generation/inference_reservation.py, core/knowledge/knowledge_base.py, core/pipeline/routing/scheduler.py |
| scripts/run_runtime_validation.py | 8982 | 0 | 2 | scripts/run_validation.py, core/pipeline/routing/scheduler.py, core/observability/structured_logger.py | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| scripts/run_validation.py | 3908 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/run_visual_benchmark.py | 8222 | 0 | 2 | None | core/database/repositories/session_repository.py, core/scene_analysis/scene_classifier_provider.py, validate_prompt_composer.py |
| scripts/run_visual_validation.py | 4516 | 0 | 2 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| scripts/runtime_validator.py | 7651 | 0 | 8 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, api/routes/upload.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/start_dev.py | 197 | 0 | 1 | None | None |
| scripts/test_hf_connection.py | 1961 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/logging/logger.py, core/database/repository.py, core/database/repositories/session_repository.py |
| scripts/test_ollama.py | 1374 | 0 | 1 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| scripts/test_product_discovery.py | 962 | 0 | 1 | None | core/vision/masking/service.py, core/router/service.py, core/generation/image_processing/service.py |
| scripts/test_proxy_direct.py | 740 | 0 | 1 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | None |
| scripts/trace_audit.py | 3886 | 0 | 1 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| scripts/validate_design_brain.py | 7921 | 0 | 2 | None | core/router/design_llm_brain.py, validate_prompt_composer.py, core/providers/design_reasoner_provider.py |
| scripts/validate_llm_brain.py | 3739 | 0 | 1 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| test_horde_connection.py | 2640 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| tests/api/test_health.py | 361 | 0 | 1 | None | main.py |
| tests/api/test_security.py | 5664 | 2 | 11 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, core/knowledge/knowledge_base.py |
| tests/api/test_vision_routes.py | 5895 | 3 | 15 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | api/routes/upload.py, scratch_test_hf_all_models.py, api/routes/versions.py |
| tests/conftest.py | 6450 | 0 | 6 | None | core/generation/session_manager.py, core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py |
| tests/core/generation/test_adaptive_feathering.py | 930 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| tests/core/generation/test_crop_inpaint.py | 1701 | 0 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| tests/core/generation/test_editing_sessions.py | 3078 | 0 | 2 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repository.py, core/database/repositories/session_repository.py, core/generation/session_manager.py |
| tests/core/generation/test_execution_profiles.py | 7995 | 0 | 5 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/lifecycle_manager.py, core/generation/profile_manager.py, core/generation/execution_planner.py |
| tests/core/generation/test_scene_operations.py | 1363 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/operations.py, tests/core/generation/test_scene_operations.py |
| tests/core/storage/test_garbage_collector.py | 2372 | 0 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, scratch_test_hf_all_models.py |
| tests/core/test_config.py | 284 | 0 | 1 | core/utils/translator.py, core/providers/ollama_design_reasoner.py, scratch_extract_routing.py | core/config/loader.py |
| tests/core/test_interactive_editing.py | 12056 | 0 | 7 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, core/scene_analysis/scene_graph_validator.py, core/generation/session_manager.py |
| tests/core/test_model_manager_runtime.py | 2597 | 4 | 8 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scratch_extract_routing.py | core/generation/gpu_scheduler.py, core/generation/inference_reservation.py, core/generation/session_manager.py |
| tests/core/test_mvp_hardening.py | 7333 | 0 | 4 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, validate_prompt_composer.py |
| tests/core/test_pipeline.py | 3698 | 0 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, core/knowledge/knowledge_base.py, core/router/renderers/base.py |
| tests/core/test_prompt_refactor.py | 5853 | 0 | 5 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, scratch_test_hf_all_models.py |
| tests/core/test_router.py | 1034 | 0 | 2 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | scratch_list_models.py, core/vision/masking/service.py, core/router/service.py |
| tests/core/test_scene_inference.py | 4292 | 1 | 8 | core/utils/translator.py, providers/vision/style_provider.py, scratch_extract_routing.py | core/scene_analysis/scene_inference.py, core/scene_analysis/scene_graph_validator.py, core/scene_analysis/scene_classifier_provider.py |
| tests/core/test_version_repository.py | 1418 | 0 | 1 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | scratch_list_models.py, core/vision/masking/service.py, core/database/version_repository.py |
| tests/providers/test_diffusers_provider.py | 1184 | 2 | 3 | tests/providers/test_diffusers_provider.py, providers/generation/sdxl_inpaint_provider.py, core/generation/model_manager.py | providers/generation/diffusers_provider.py, tests/providers/test_diffusers_provider.py |
| tests/providers/test_health_and_openrouter.py | 2101 | 0 | 2 | None | core/knowledge/knowledge_base.py, providers/llm/openrouter_provider.py, core/router/renderers/base.py |
| tests/providers/test_local_basic_provider.py | 1230 | 0 | 2 | audit_steps_2_4.py, core/queue/celery_app.py, tests/conftest.py | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| tests/providers/test_sam_cache.py | 2516 | 1 | 4 | None | providers/vision/sam_provider.py, core/database/repository.py, core/database/repositories/session_repository.py |
| tests/providers/test_storage_providers.py | 2775 | 0 | 2 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| tests/test_end_to_end_loop.py | 5963 | 0 | 1 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| tests/test_failure_injection.py | 4645 | 0 | 3 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| tests/test_geometry_enforcement.py | 8752 | 0 | 8 | None | core/generation/gpu_scheduler.py, core/generation/session_manager.py, core/database/repositories/session_repository.py |
| tests/test_long_session_stabilization.py | 5181 | 0 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, validate_prompt_composer.py |
| tests/test_mobile_api.py | 5934 | 0 | 5 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| tests/test_p0_features.py | 5655 | 0 | 8 | core/utils/translator.py, scratch_extract_routing.py, core/scene_analysis/transformation_intelligence.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/knowledge/knowledge_base.py |
| tests/test_p1_visual_intelligence.py | 14475 | 0 | 14 | None | core/database/repositories/session_repository.py, core/generation/session_manager.py, validate_prompt_composer.py |
| tests/test_p25_hardening.py | 16955 | 0 | 14 | None | core/generation/session_manager.py, core/database/repositories/session_repository.py, core/knowledge/knowledge_base.py |
| tests/test_p35_runtime_isolation.py | 10174 | 2 | 16 | scripts/run_validation.py, core/pipeline/routing/scheduler.py, core/observability/structured_logger.py | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| tests/test_p3_semantic_runtime.py | 7968 | 0 | 6 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scripts/run_validation.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, validate_prompt_composer.py |
| tests/test_p4_distributed_runtime.py | 11404 | 0 | 12 | core/generation/gpu_scheduler.py, core/generation/session_manager.py, scripts/run_validation.py | core/generation/gpu_scheduler.py, core/generation/inference_reservation.py, core/generation/session_manager.py |
| tests/test_production_suite.py | 10510 | 0 | 28 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, scratch_test_hf_all_models.py |
| tests/test_rpil.py | 28965 | 0 | 22 | None | core/generation/inference_reservation.py, providers/generation/sdxl_inpaint_provider.py, scripts/run_validation.py |
| tests/test_version_restore.py | 3230 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | scratch_list_models.py, core/database/repositories/session_repository.py, core/scene_analysis/scene_graph_validator.py |
| tests/validation/test_design_intelligence.py | 5363 | 3 | 16 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/router/design_llm_brain.py, core/providers/design_reasoner_provider.py |
| tests/validation/test_failures.py | 2156 | 0 | 1 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | scratch_list_models.py, core/database/repository.py, core/database/repositories/session_repository.py |
| tests/validation/test_modern_generation.py | 5410 | 0 | 7 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/observability/metrics_registry.py |
| tests/validation/test_phase2_scenarios.py | 15451 | 0 | 15 | scripts/run_validation.py, core/observability/structured_logger.py, tests/core/test_mvp_hardening.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/critic/reroll_orchestrator.py |
| tests/validation/test_pipelines.py | 5940 | 0 | 2 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/generation/session_manager.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| tests/validation/test_reasoning_engine.py | 5059 | 0 | 9 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/critic/reroll_orchestrator.py |
| tests/validation/test_stability_stress.py | 11911 | 0 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_extract_routing.py | core/database/repositories/session_repository.py, core/generation/session_manager.py, validate_prompt_composer.py |
| trace_style_path.py | 4148 | 0 | 1 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| validate_intent_expansion.py | 11075 | 1 | 6 | scratch_test_hf_inpaint.py, api/routes/upload.py, scratch_test_hf_all_models.py | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| validate_phase13_final.py | 13506 | 1 | 9 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| validate_phase13_full.py | 11163 | 0 | 6 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |
| validate_prompt_composer.py | 3860 | 0 | 2 | scripts/run_validation.py, core/observability/structured_logger.py, scripts/validate_design_brain.py | core/database/repositories/session_repository.py, validate_prompt_composer.py, core/router/room_program.py |
| verify_ic_light.py | 3234 | 0 | 2 | None | core/database/repositories/session_repository.py, validate_prompt_composer.py, tests/core/test_model_manager_runtime.py |
| verify_images.py | 2739 | 0 | 3 | None | core/database/repository.py, core/database/repositories/session_repository.py, validate_prompt_composer.py |
| verify_phase13.py | 9132 | 0 | 7 | None | core/database/repositories/session_repository.py, providers/vision/segmentation_provider.py, core/scene_analysis/scene_classifier_provider.py |

## 2. ТОП-20 САМЫХ БОЛЬШИХ МОДУЛЕЙ

| Rank | File Path | Size (Bytes) |
| :--- | :--- | :--- |
| 1 | core/pipeline/stages/generation_stage.py | 76183 |
| 2 | core/product_intelligence/ranking_v2.py | 34457 |
| 3 | core/scene_analysis/transformation_intelligence.py | 30746 |
| 4 | tests/test_rpil.py | 28965 |
| 5 | api/routes/sessions.py | 27625 |
| 6 | core/design_reasoning/semantic_style_reasoner.py | 23568 |
| 7 | scripts/run_prompt_quality_audit.py | 23008 |
| 8 | core/router/prompt_composer.py | 18896 |
| 9 | core/product_intelligence/catalog.py | 18178 |
| 10 | core/storage/asset_storage_adapter.py | 18096 |
| 11 | main.py | 17974 |
| 12 | api/routes/tasks.py | 17471 |
| 13 | tests/test_p25_hardening.py | 16955 |
| 14 | api/routes/vision.py | 16016 |
| 15 | core/router/intent_expansion_layer.py | 15883 |
| 16 | core/pipeline/stages/mask_prepare.py | 15615 |
| 17 | core/database/repositories/session_repository.py | 15528 |
| 18 | tests/validation/test_phase2_scenarios.py | 15451 |
| 19 | core/generation/image_processing/mask_processor.py | 15154 |
| 20 | core/product_intelligence/matching.py | 14800 |

## 3. ТОП-20 САМЫХ СВЯЗАННЫХ МОДУЛЕЙ

| Rank | File Path | In/Out Degree |
| :--- | :--- | :--- |
| 1 | core/router/prompt_composer.py | 375 |
| 2 | core/product_intelligence/catalog.py | 277 |
| 3 | core/generation/image_processing/mask_processor.py | 254 |
| 4 | core/router/intent_expansion_layer.py | 251 |
| 5 | core/scene_analysis/transformation_intelligence.py | 250 |
| 6 | core/providers/ollama_design_reasoner.py | 241 |
| 7 | scratch_analyze_generation_stage.py | 238 |
| 8 | core/router/scene_aware_prompt_augmenter.py | 227 |
| 9 | core/knowledge/concept_normalizer.py | 225 |
| 10 | core/knowledge/scene_dominance_engine.py | 225 |
| 11 | core/utils/translator.py | 225 |
| 12 | scripts/run_prompt_quality_audit.py | 214 |
| 13 | scratch_extract_routing.py | 210 |
| 14 | tests/test_p35_runtime_isolation.py | 203 |
| 15 | scratch_test_hf_all_models.py | 192 |
| 16 | core/pipeline/stages/postprocess.py | 192 |
| 17 | core/database/repositories/session_repository.py | 191 |
| 18 | tests/core/test_version_repository.py | 186 |
| 19 | core/database/version_repository.py | 177 |
| 20 | core/database/repositories/product_repository.py | 177 |

## 4. DEAD FILES & DEAD CLASSES

### Dead Files
* benchmark_providers.py
* run_end_to_end.py
* scratch_check_gpu.py
* scratch_check_tables.py
* scratch_extract_routing.py
* scratch_extract_routing2.py
* scratch_find_calls.py
* scratch_find_variants.py
* scratch_simulate_prompt.py
* scratch_simulate_segformer_unload.py
* trace_style_path.py
* verify_ic_light.py
* verify_images.py
* verify_phase13.py
* api/__init__.py
* api/dto/__init__.py
* providers/__init__.py
* providers/llm/__init__.py
* providers/storage/__init__.py
