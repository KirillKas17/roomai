import pytest
import os
from PIL import Image

from core.scene_analysis.scene_graph_engine import SceneGraphEngine
from core.design_reasoning.layout_reasoner import LayoutReasoner
from core.scene_analysis.reflection_detector import ReflectionDetector
from core.materials.material_reasoner import MaterialReasoner
from core.design_reasoning.semantic_style_reasoner import SemanticStyleReasoner
from core.critic.reroll_orchestrator import RerollOrchestrator
from developer_debug_visualizer import DeveloperDebugVisualizer


@pytest.fixture
def sample_image(tmp_path):
    # Создаем простую серую картинку для тестов
    img_path = os.path.join(tmp_path, "test_room.png")
    img = Image.new("RGB", (256, 256), color=(200, 200, 200))
    img.save(img_path)
    return img_path


@pytest.fixture
def mock_objects():
    return [
        {"label": "sofa", "bbox": [0.1, 0.5, 0.4, 0.85], "confidence": 0.85},
        {"label": "tv", "bbox": [0.1, 0.1, 0.4, 0.35], "confidence": 0.90},
        {"label": "door", "bbox": [0.85, 0.2, 0.95, 0.80], "confidence": 0.95},
        {"label": "window", "bbox": [0.5, 0.05, 0.75, 0.4], "confidence": 0.88}
    ]


@pytest.mark.asyncio
async def test_scene_graph_engine(sample_image, mock_objects):
    engine = SceneGraphEngine()
    graph = await engine.analyze_scene(sample_image, mock_objects)
    
    assert len(graph.objects) == 4
    assert any(o.label == "sofa" for o in graph.objects)
    # Должен быть вычислен faces tv
    assert any("sofa faces tv" in r for r in graph.relations)
    assert len(graph.blocked_zones) > 0
    assert len(graph.walking_paths) > 0


@pytest.mark.asyncio
async def test_layout_reasoner(sample_image, mock_objects):
    engine = SceneGraphEngine()
    graph = await engine.analyze_scene(sample_image, mock_objects)
    
    reasoner = LayoutReasoner()
    result = reasoner.validate_layout(graph)
    
    # Скор должен быть рассчитан
    assert 0.0 <= result.score <= 1.0
    # Так как проход перед дверью свободен, а диван расположен у стены, 
    # проверим, есть ли замечания
    assert isinstance(result.issues, list)


@pytest.mark.asyncio
async def test_reflection_detector(sample_image):
    detector = ReflectionDetector()
    
    # 1. Без зеркал
    res = await detector.detect_reflections(sample_image, [])
    assert res.mirrors_detected is False
    assert res.use_conservative_mode is False
    
    # 2. С зеркалом
    res_mirror = await detector.detect_reflections(sample_image, [{"label": "mirror", "bbox": [0.3, 0.2, 0.5, 0.6], "confidence": 0.9}])
    assert res_mirror.mirrors_detected is True
    assert res_mirror.use_conservative_mode is True
    assert res_mirror.suggested_strength_cap < 0.70


@pytest.mark.asyncio
async def test_material_reasoner(sample_image, mock_objects):
    engine = SceneGraphEngine()
    graph = await engine.analyze_scene(sample_image, mock_objects)
    
    reasoner = MaterialReasoner()
    res = await reasoner.analyze_materials(sample_image, graph)
    
    assert "floor" in res.detected_materials
    assert isinstance(res.conflicts, list)
    assert isinstance(res.is_harmonious, bool)


@pytest.mark.asyncio
async def test_semantic_style_reasoner():
    reasoner = SemanticStyleReasoner()
    plan = await reasoner.plan_style("Make it minimalist Japandi", "Japandi")
    
    assert plan.style_name.lower() == "japandi"
    assert len(plan.recommended_materials) > 0
    assert len(plan.positive_prompts) > 0


@pytest.mark.asyncio
async def test_reroll_orchestrator(sample_image, mock_objects):
    orchestrator = RerollOrchestrator()
    
    decision = await orchestrator.evaluate_and_decide(
        image_path=sample_image,
        depth_map_path=None,
        objects_data=mock_objects,
        style_preset="japandi",
        material_harmonious=True,
        dominant_colors=["#ffffff", "#eaeaea"],
        image_stats={"brightness": 0.5, "contrast": 0.15},
        current_strength=0.75,
        reroll_count=0
    )
    
    assert isinstance(decision.should_reroll, bool)
    assert 0.0 <= decision.final_score <= 1.0
    assert "geometry" in decision.scores


def test_developer_debug_visualizer(sample_image, tmp_path):
    visualizer = DeveloperDebugVisualizer()
    
    scene_graph = {
        "objects": [{"label": "sofa", "bbox": [0.1, 0.5, 0.4, 0.85], "confidence": 0.85}],
        "walking_paths": [[[0.5, 0.9], [0.5, 0.5]]],
        "focal_points": ["room_center"]
    }
    
    critic_results = {
        "geometry": 0.85,
        "object": 0.90,
        "design": 0.80,
        "lighting": 0.75,
        "artifact": 0.85
    }
    
    out_path = os.path.join(tmp_path, "debug_overlay.png")
    
    res = visualizer.visualize(
        image_path=sample_image,
        scene_graph=scene_graph,
        reflection_analysis={"has_reflection_hazard": True, "suggested_strength_cap": 0.65},
        layout_analysis={"is_valid": True, "score": 0.85},
        style_plan={"style_name": "Japandi"},
        critic_results=critic_results,
        output_path=out_path
    )
    
    assert os.path.exists(res)
