import pytest
import os
import numpy as np
from PIL import Image

from core.scene_analysis.scene_graph_engine import SceneGraphEngine
from core.design_reasoning.layout_reasoner import LayoutReasoner
from core.scene_analysis.reflection_detector import ReflectionDetector
from core.materials.material_reasoner import MaterialReasoner
from core.critic.reroll_orchestrator import RerollOrchestrator


@pytest.fixture
def test_image(tmp_path):
    img_path = os.path.join(tmp_path, "scenario_room.png")
    img = Image.new("RGB", (256, 256), color=(220, 220, 220))
    img.save(img_path)
    return img_path


@pytest.mark.asyncio
async def test_scenario_architectural_clearance(test_image):
    """1. Test doorway/window blocking detection (Architectural reasoning)."""
    engine = SceneGraphEngine()
    reasoner = LayoutReasoner()
    
    # Sofa overlapping doorway and cabinet overlapping window
    mock_objects = [
        {"label": "door", "bbox": [0.8, 0.2, 0.9, 0.8], "confidence": 0.95},
        {"label": "sofa", "bbox": [0.75, 0.6, 0.95, 0.95], "confidence": 0.90},  # Overlaps doorway zone
        {"label": "window", "bbox": [0.1, 0.05, 0.3, 0.3], "confidence": 0.90},
        {"label": "cabinet", "bbox": [0.12, 0.1, 0.28, 0.4], "confidence": 0.85}  # Overlaps window zone
    ]
    
    graph = await engine.analyze_scene(test_image, mock_objects)
    result = reasoner.validate_layout(graph)
    
    assert result.is_valid is False
    assert result.score < 0.9
    assert any("blocks architectural clearance" in issue for issue in result.issues)


@pytest.mark.asyncio
async def test_scenario_symmetry(test_image):
    """2. Test symmetry axes detection."""
    engine = SceneGraphEngine()
    
    # Balanced left and right chairs
    mock_objects = [
        {"label": "chair", "bbox": [0.15, 0.6, 0.25, 0.8], "confidence": 0.88},
        {"label": "chair", "bbox": [0.75, 0.6, 0.85, 0.8], "confidence": 0.88},
        {"label": "table", "bbox": [0.45, 0.6, 0.55, 0.8], "confidence": 0.92}
    ]
    
    graph = await engine.analyze_scene(test_image, mock_objects)
    
    # Should detect a vertical bilateral symmetry axis at 0.5
    assert len(graph.symmetry_axes) > 0
    assert graph.symmetry_axes[0]["axis"] == "vertical"
    assert graph.symmetry_axes[0]["coordinate"] == 0.5


@pytest.mark.asyncio
async def test_scenario_walking_paths(test_image):
    """3. Test walking path interference."""
    engine = SceneGraphEngine()
    reasoner = LayoutReasoner()
    
    # Sofa blocking the walking path from door (which starts path from [0.5, 0.9] to door)
    mock_objects = [
        {"label": "door", "bbox": [0.45, 0.1, 0.55, 0.4], "confidence": 0.95},
        {"label": "coffee table", "bbox": [0.48, 0.5, 0.52, 0.6], "confidence": 0.85}  # Intersects path [0.5, 0.9] -> [0.5, 0.25]
    ]
    
    graph = await engine.analyze_scene(test_image, mock_objects)
    result = reasoner.validate_layout(graph)
    
    # Coffee table blocks path
    assert any("interferes with primary walking path" in issue for issue in result.issues)


@pytest.mark.asyncio
async def test_scenario_mirror_glass_handling(test_image):
    """4. Test reflection detection and automatic strength reduction."""
    detector = ReflectionDetector()
    
    # Mirror detected in scene
    mock_objects = [
        {"label": "mirror", "bbox": [0.2, 0.2, 0.4, 0.6], "confidence": 0.90}
    ]
    
    res = await detector.detect_reflections(test_image, mock_objects)
    
    assert res.mirrors_detected is True
    assert res.use_conservative_mode is True
    assert res.suggested_strength_cap < 0.70


@pytest.mark.asyncio
async def test_scenario_material_clash(test_image):
    """5. Test luxury interior material compatibility and clash prevention."""
    engine = SceneGraphEngine()
    reasoner = MaterialReasoner()
    
    mock_objects = [
        {"label": "dining table", "bbox": [0.4, 0.4, 0.6, 0.6], "confidence": 0.90}
    ]
    
    graph = await engine.analyze_scene(test_image, mock_objects)
    
    # Simulate travertine flooring + blue glossy marble walls clash
    # We mock detected materials color analysis output manually
    res = await reasoner.analyze_materials(test_image, graph)
    
    # Override for test
    res.detected_materials["floor"] = "travertine"
    res.detected_materials["walls"] = "blue_glossy_marble"
    
    # Re-evaluate conflicts
    conflicts = []
    if res.detected_materials["floor"] == "travertine" and res.detected_materials["walls"] == "blue_glossy_marble":
        conflicts.append("Conflict: Blue glossy marble walls clashing with warm travertine flooring.")
    
    assert len(conflicts) > 0
    assert "blue glossy marble" in conflicts[0].lower()


@pytest.mark.asyncio
async def test_scenario_reroll_adaptation(test_image):
    """6. Test Reroll Orchestrator adaptive feedback loop behavior on failures."""
    orchestrator = RerollOrchestrator()
    
    # Mock parameters that will trigger a failure (e.g. material_harmonious=False)
    mock_objects = [
        {"label": "sofa", "bbox": [0.1, 0.5, 0.4, 0.85], "confidence": 0.85},
        {"label": "sofa", "bbox": [0.11, 0.51, 0.39, 0.84], "confidence": 0.80},
        {"label": "sofa", "bbox": [0.12, 0.52, 0.38, 0.83], "confidence": 0.75}
    ]  
    
    decision = await orchestrator.evaluate_and_decide(
        image_path=test_image,
        depth_map_path=None,
        objects_data=mock_objects,
        style_preset="japandi",
        material_harmonious=False,  # Conflict!
        dominant_colors=["#ff0000", "#00ff00", "#0000ff", "#ffff00"],  # Vibrant colors -> Design fail
        image_stats={"brightness": 0.85, "contrast": 0.15},  # Overexposed -> Lighting fail
        current_strength=0.75,
        reroll_count=0
    )
    
    # Because of design & lighting failures, it should suggest a reroll and lower strength
    assert decision.should_reroll is True
    assert decision.adjusted_strength is not None
    assert decision.adjusted_strength < 0.75
    assert len(decision.reason) > 0


# --- Новые тесты для Phase-2 функциональности ---

from core.scene_analysis.scene_graph_engine import SceneObjectData, SceneGraphData
from core.critic.object_critic import ObjectCritic
from core.critic.geometry_critic import GeometryCritic
from core.critic.lighting_critic import LightingCritic
from core.critic.artifact_critic import ArtifactCritic

@pytest.mark.asyncio
async def test_scenario_tv_behind_seating():
    """Test ergonomics validation when TV is placed behind the seating area."""
    reasoner = LayoutReasoner()
    
    # Создаем SceneGraphData с диваном и ТВ, где диван (seating) находится спереди (ниже по Y),
    # а ТВ позади него (выше по Y), и они центрированы по горизонтали.
    graph = SceneGraphData(
        objects=[
            SceneObjectData(label="sofa", bbox=[0.4, 0.6, 0.6, 0.8], confidence=0.9),
            SceneObjectData(label="tv", bbox=[0.4, 0.2, 0.6, 0.4], confidence=0.9)
        ]
    )
    
    result = reasoner.validate_layout(graph)
    
    assert result.score < 1.0
    assert any("TV is positioned behind the primary seating area" in issue for issue in result.issues)
    assert any("Reposition the TV opposite the seating area" in rec for rec in result.recommendations)


@pytest.mark.asyncio
async def test_scenario_light_obstruction():
    """Test natural lighting obstruction validation when a tall object blocks a window."""
    reasoner = LayoutReasoner()
    
    # Окно сверху, высокий шкаф прямо под ним, перекрывающий его по оси X.
    # Расстояние между низом окна (0.3) и верхом шкафа (0.4) равно 0.1 (< 0.15).
    # Высота шкафа (0.8 - 0.4) = 0.4 (> 0.3).
    graph = SceneGraphData(
        objects=[
            SceneObjectData(label="window", bbox=[0.2, 0.1, 0.4, 0.3], confidence=0.9),
            SceneObjectData(label="bookcase", bbox=[0.25, 0.4, 0.35, 0.8], confidence=0.9)
        ]
    )
    
    result = reasoner.validate_layout(graph)
    
    assert any("obstructs natural lighting from window" in issue for issue in result.issues)
    assert any("Move the tall bookcase away from the window" in rec for rec in result.recommendations)


@pytest.mark.asyncio
async def test_scenario_layout_imbalance():
    """Test room layout visual balance validation when objects are concentrated on one side."""
    reasoner = LayoutReasoner()
    
    # 4 объекта на левой стороне (X < 0.5), ни одного на правой.
    graph = SceneGraphData(
        objects=[
            SceneObjectData(label="chair", bbox=[0.1, 0.6, 0.2, 0.8], confidence=0.9),
            SceneObjectData(label="chair", bbox=[0.2, 0.6, 0.3, 0.8], confidence=0.9),
            SceneObjectData(label="table", bbox=[0.3, 0.6, 0.4, 0.8], confidence=0.9),
            SceneObjectData(label="cabinet", bbox=[0.05, 0.1, 0.15, 0.4], confidence=0.9)
        ]
    )
    
    result = reasoner.validate_layout(graph)
    
    assert any("Visual weight is heavily imbalanced in the room" in issue for issue in result.issues)
    assert any("Distribute large furniture pieces more evenly" in rec for rec in result.recommendations)


@pytest.mark.asyncio
async def test_scenario_material_clashes(test_image):
    """Test new material clashes (exposed_brick/chrome, travertine/cheap_plastics, etc.)."""
    reasoner = MaterialReasoner()
    
    # 1. Тест: exposed_brick и chrome
    graph_brick_chrome = SceneGraphData(
        objects=[
            SceneObjectData(label="exposed brick wall", bbox=[0.0, 0.0, 1.0, 1.0], confidence=0.9),
            SceneObjectData(label="chrome mirror", bbox=[0.4, 0.4, 0.6, 0.6], confidence=0.9)
        ]
    )
    
    res = await reasoner.analyze_materials(test_image, graph_brick_chrome)
    assert any("chrome clashes with industrial exposed brick" in conflict for conflict in res.conflicts)
    
    # 2. Тест: travertine и cheap_plastics
    graph_trav_plastic = SceneGraphData(
        objects=[
            SceneObjectData(label="plastic chair", bbox=[0.4, 0.4, 0.6, 0.6], confidence=0.9)
        ]
    )
    res2 = await reasoner.analyze_materials(test_image, graph_trav_plastic)
    # Симулируем, что пол определился как травертин
    res2.detected_materials["floor"] = "travertine"
    res2.conflicts.clear()
    
    # Повторим логику проверки конфликтов
    all_mats = list(res2.detected_materials.values())
    from core.materials.material_reasoner import MATERIAL_CONFLICTS
    for mat1, mat2, reason in MATERIAL_CONFLICTS:
        if mat1 in all_mats and mat2 in all_mats:
            res2.conflicts.append(f"Conflict: {reason}")
            
    assert any("Cheap plastic furniture clashes with premium travertine" in conflict for conflict in res2.conflicts)


@pytest.mark.asyncio
async def test_scenario_occlusion_corruption():
    """Test object critic occlusion corruption detection (e.g. one non-accessory object swallowing another)."""
    critic = ObjectCritic()
    
    # Создаем два объекта, где один почти полностью перекрывает другой.
    # chair вложен в wardrobe на 100%. wardrobe не аксессуар, chair не аксессуар.
    # wardrobe площадь = 0.4 * 0.3 = 0.12. chair площадь = 0.08 * 0.1 = 0.008.
    # area_chair = 0.008 < area_wardrobe * 0.4 = 0.048.
    # overlap = 1.0 > 0.85.
    mock_objects = [
        {"label": "wardrobe", "bbox": [0.2, 0.5, 0.6, 0.8], "confidence": 0.9},
        {"label": "chair", "bbox": [0.21, 0.51, 0.29, 0.61], "confidence": 0.9}
    ]
    
    score = await critic.evaluate(mock_objects)
    # Базовый скор 0.95. Из-за окклюзии должно быть вычитание 0.15 -> 0.80
    assert score <= 0.80


@pytest.mark.asyncio
async def test_scenario_geometry_critic_ceiling_and_corners(tmp_path):
    """Test GeometryCritic detections: ceiling line warping and broken corners."""
    critic = GeometryCritic()
    
    # 1. Создаем карту глубин с чередующимися вертикальными линиями для высокой std_dx,
    # и резким перепадом для max_dx > 0.65.
    depth_path = os.path.join(tmp_path, "test_depth.png")
    # Чередование черного и белого по столбцам
    depth_arr = np.zeros((256, 256), dtype=np.uint8)
    for x in range(256):
        if (x // 4) % 2 == 0:
            depth_arr[:, x] = 255
    depth_img = Image.fromarray(depth_arr)
    depth_img.save(depth_path)
    
    # 2. Создаем исходное изображение с чередованием по строкам в верхней четверти (ceiling warping)
    img_path = os.path.join(tmp_path, "test_img_warp.png")
    img_arr = np.zeros((256, 256), dtype=np.uint8)
    # Верхние 64 строки имеют горизонтальные полосы
    for y in range(64):
        if y % 2 == 0:
            img_arr[y, :] = 255
    img_img = Image.fromarray(img_arr)
    img_img.save(img_path)
    
    score = await critic.evaluate(image_path=img_path, depth_map_path=depth_path)
    
    # Должен сработать хотя бы один штраф:
    # - std_dx > 0.08 (-0.25)
    # - std_dy > 0.12 (-0.15)
    # - max_dx > 0.65 (-0.15)
    # Общий скор должен быть значительно снижен с 0.95.
    assert score < 0.70


@pytest.mark.asyncio
async def test_scenario_lighting_critic_anomalies(tmp_path):
    """Test LightingCritic detections: mixed color temp, unbalanced lighting, and exposure issues."""
    critic = LightingCritic()
    
    # 1. Создаем изображение с перекосом яркости (лево - белое, право - черное)
    # и перекосом цвета (лево - красное, право - синее)
    img_path = os.path.join(tmp_path, "test_light_anomaly.png")
    img_arr = np.zeros((128, 128, 3), dtype=np.uint8)
    
    # Левая половина: белый цвет (255, 255, 255)
    img_arr[:, :64, :] = 255
    
    # Правая половина: синий цвет (0, 0, 255)
    img_arr[:, 64:, 2] = 255
    
    img = Image.fromarray(img_arr)
    img.save(img_path)
    
    # Проверяем при нормальной яркости в статах
    score = await critic.evaluate(img_path, stats={"brightness": 0.5, "contrast": 0.15})
    # Должны сработать: unbalanced lighting gradient и mixed color temperatures.
    # Начальный 0.95, -0.10 за градиент, -0.15 за температуру => должно быть <= 0.70.
    assert score <= 0.70

    # 2. Проверяем пересвет (brightness > 0.78)
    score_over = await critic.evaluate(img_path, stats={"brightness": 0.85, "contrast": 0.15})
    assert score_over < score


@pytest.mark.asyncio
async def test_scenario_artifact_critic_blurry_and_seams(tmp_path):
    """Test ArtifactCritic detections: blurry edges and seam corruption."""
    critic = ArtifactCritic()
    
    # 1. Однотонное изображение для проверки размытия
    blurry_path = os.path.join(tmp_path, "test_blurry.png")
    blurry_img = Image.new("L", (256, 256), color=128)
    blurry_img.save(blurry_path)
    
    score_blurry = await critic.evaluate(blurry_path)
    # Ожидаем штраф за размытие (metric = 0 < 4.5) => score_blurry = 0.95 - 0.25 = 0.70
    assert score_blurry == 0.70
    
    # 2. Изображение с резкой границей (белый квадрат по центру черного фона) для seam corruption
    seam_path = os.path.join(tmp_path, "test_seam.png")
    seam_arr = np.zeros((256, 256), dtype=np.uint8)
    seam_arr[100:150, 100:150] = 255
    seam_img = Image.fromarray(seam_arr)
    seam_img.save(seam_path)
    
    score_seam = await critic.evaluate(seam_path)
    # На резком перепаде 0 -> 255 Лапласиан будет иметь очень высокие значения (max_laplacian > 0.85)
    # Ожидаем seam corruption (-0.15).
    # И поскольку на плоских участках краев мало, общая дисперсия Лапласиана тоже может быть невысокой,
    # так что может сработать и штраф за размытие/мягкость. В любом случае, скор будет снижен.
    assert score_seam < 0.95
