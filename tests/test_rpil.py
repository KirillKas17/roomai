import pytest
from PIL import Image

from core.product_intelligence.catalog import (
    normalize_attribute,
    MockCLIPProvider,
    MockAttributeExtractor,
    VisionAttributeExtractor,
    ingest_catalog_item
)
from core.product_intelligence.matching import (
    cosine_similarity,
    compute_price_score,
    score_attributes,
    match_object_to_products
)
from core.product_intelligence.style import infer_style
from core.product_intelligence.composition import build_room_shopping_list
from core.product_intelligence.revenue import generate_affiliate_url
from core.product_intelligence.learning import record_user_feedback, calculate_product_boost
from core.database.repositories.product_repository import ProductRepository

from api.routes.products import ingest_product, match_object, compose_room_shopping_list, record_feedback
from api.dto.products import (
    CatalogItemIngestDTO,
    CatalogItemAttributesDTO,
    SceneGraphObjectDTO,
    ObjectMatchRequestDTO,
    SceneGraphDTO,
    RoomCompositionRequestDTO,
    FeedbackRequestDTO
)

@pytest.mark.asyncio
async def test_normalize_attribute():
    assert normalize_attribute("color", "Light Beige") == "beige"
    assert normalize_attribute("color", "sand") == "beige"
    assert normalize_attribute("color", "red") == "red"
    assert normalize_attribute("material", "Velvet") == "fabric"
    assert normalize_attribute("material", "textile") == "fabric"
    assert normalize_attribute("material", "wood") == "wood"
    assert normalize_attribute("material", "unknown") == "unknown"

@pytest.mark.asyncio
async def test_mock_clip_provider():
    provider = MockCLIPProvider()
    
    # Text embedding
    txt_emb = await provider.encode_text("sofa")
    assert len(txt_emb) == 512
    # Vector should be normalized
    norm = sum(x*x for x in txt_emb) ** 0.5
    assert pytest.approx(norm, 1e-5) == 1.0

    # Image embedding from a simple PIL Image
    img = Image.new("RGB", (64, 64), (100, 150, 200))
    img_emb = await provider.encode_image(img)
    assert len(img_emb) == 512
    norm = sum(x*x for x in img_emb) ** 0.5
    assert pytest.approx(norm, 1e-5) == 1.0

@pytest.mark.asyncio
async def test_mock_attribute_extractor():
    extractor = MockAttributeExtractor()
    attrs = await extractor.extract_attributes(None, "Диван угловой бежевый велюр")
    assert attrs["type"] == "sofa"
    assert attrs["color"] == "beige"
    assert attrs["material"] == "fabric"

@pytest.mark.asyncio
async def test_product_repository_crud(db_session):
    repo = ProductRepository(db_session)
    
    # 1. Insert item
    item_data = {
        "product_id": "test_sofa_001",
        "title": "Удобный диван",
        "category": "sofa",
        "image": "images/test_sofa.png",
        "price": 25000,
        "attributes": {"color": "beige", "material": "fabric", "style": "modern"},
        "embedding": [0.1] * 512,
        "source": "ozon"
    }
    
    db_item = await repo.upsert_catalog_item(item_data)
    assert db_item.product_id == "test_sofa_001"
    assert db_item.price == 25000
    
    # 2. Get item
    fetched = await repo.get_catalog_item("test_sofa_001")
    assert fetched is not None
    assert fetched.title == "Удобный диван"
    assert fetched.attributes["color"] == "beige"
    
    # 3. Get by category
    by_cat = await repo.get_catalog_items_by_category("sofa")
    assert len(by_cat) == 1
    
    # 4. Feedback
    feedback = await repo.add_feedback(
        product_id="test_sofa_001",
        event_type="click"
    )
    assert feedback.id is not None
    assert feedback.event_type == "click"
    
    counts = await repo.get_product_feedback_counts("test_sofa_001")
    assert counts["click"] == 1
    assert counts["purchase"] == 0

@pytest.mark.asyncio
async def test_catalog_ingestion_pipeline(db_session):
    clip = MockCLIPProvider()
    extractor = VisionAttributeExtractor(clip)
    
    item_input = {
        "product_id": "wb_chair_12",
        "title": "Стул деревянный классический",
        "category": "chair",
        "image": None,
        "price": 4500,
        "attributes": {},
        "source": "wb"
    }
    
    result = await ingest_catalog_item(item_input, db_session, clip, extractor)
    assert result["product_id"] == "wb_chair_12"
    assert result["attributes"]["color"] == "unknown"  # No color in title
    assert result["attributes"]["material"] == "wood"   # "деревянный"
    assert result["embedding_length"] == 512

@pytest.mark.asyncio
async def test_cosine_similarity():
    v1 = [1.0, 0.0, 0.0]
    v2 = [1.0, 0.0, 0.0]
    assert pytest.approx(cosine_similarity(v1, v2), 1e-5) == 1.0
    
    v3 = [0.0, 1.0, 0.0]
    assert pytest.approx(cosine_similarity(v1, v3), 1e-5) == 0.0

@pytest.mark.asyncio
async def test_price_alignment_score():
    assert compute_price_score(50000, 50000) == 1.0
    assert compute_price_score(40000, 50000) == 0.8
    assert compute_price_score(80000, 50000) == 0.4
    assert compute_price_score(150000, 50000) == 0.0

@pytest.mark.asyncio
async def test_attribute_scoring():
    prod_attrs = {"color": "beige", "material": "fabric"}
    scene_attrs = {"color": "beige", "material": "fabric"}
    res = score_attributes(prod_attrs, scene_attrs)
    assert res["score"] == 1.0
    assert "color_match" in res["reasons"]
    assert "material_match" in res["reasons"]

    prod_attrs_mismatch = {"color": "black", "material": "wood"}
    res_mismatch = score_attributes(prod_attrs_mismatch, scene_attrs)
    assert res_mismatch["score"] == 0.0

@pytest.mark.asyncio
async def test_object_matching_engine(db_session):
    clip = MockCLIPProvider()
    repo = ProductRepository(db_session)
    
    # Insert some catalog items
    await repo.upsert_catalog_item({
        "product_id": "ozon_sofa_beige",
        "title": "Бежевый диван Ozon",
        "category": "sofa",
        "price": 30000,
        "attributes": {"color": "beige", "material": "fabric"},
        "embedding": await clip.encode_text("beige fabric sofa"),
        "source": "ozon"
    })
    await repo.upsert_catalog_item({
        "product_id": "ozon_sofa_black",
        "title": "Черный кожаный диван Ozon",
        "category": "sofa",
        "price": 60000,
        "attributes": {"color": "black", "material": "leather"},
        "embedding": await clip.encode_text("black leather sofa"),
        "source": "ozon"
    })

    scene_object = {
        "object_id": "sofa_123",
        "type": "sofa",
        "color": "beige",
        "material": "fabric",
        "style_hint": "modern"
    }

    res = await match_object_to_products(
        scene_object=scene_object,
        session=db_session,
        clip_provider=clip,
        target_price=35000
    )

    assert res["object_id"] == "sofa_123"
    assert len(res["matches"]) >= 1
    best_match = res["matches"][0]
    assert best_match["product_id"] == "ozon_sofa_beige"
    assert best_match["score"] > 0.3
    assert "color_match" in best_match["reason"]

@pytest.mark.asyncio
async def test_visual_consistency_filter(db_session):
    clip = MockCLIPProvider()
    repo = ProductRepository(db_session)
    
    # Вставляем товары с геометрическими атрибутами формы
    await repo.upsert_catalog_item({
        "product_id": "sofa_match",
        "title": "Match Sofa",
        "category": "sofa",
        "price": 30000,
        "attributes": {"color": "beige", "material": "fabric", "shape": {"armrest": "straight", "legs": "wooden"}},
        "embedding": await clip.encode_text("sofa"),
        "source": "ozon"
    })
    await repo.upsert_catalog_item({
        "product_id": "sofa_mismatch_armrest",
        "title": "Mismatch Armrest",
        "category": "sofa",
        "price": 32000,
        "attributes": {"color": "beige", "material": "fabric", "shape": {"armrest": "rounded", "legs": "wooden"}},
        "embedding": await clip.encode_text("sofa"),
        "source": "ozon"
    })
    await repo.upsert_catalog_item({
        "product_id": "sofa_mismatch_legs",
        "title": "Mismatch Legs",
        "category": "sofa",
        "price": 33000,
        "attributes": {"color": "beige", "material": "fabric", "shape": {"armrest": "straight", "legs": "metal"}},
        "embedding": await clip.encode_text("sofa"),
        "source": "ozon"
    })

    scene_object = {
        "object_id": "sofa_test",
        "type": "sofa",
        "shape": {"armrest": "straight", "legs": "wooden"}
    }

    res = await match_object_to_products(
        scene_object=scene_object,
        session=db_session,
        clip_provider=clip
    )

    # Проверяем, что отсекаются неконсистентные формы
    product_ids = [m["product_id"] for m in res["matches"]]
    assert "sofa_match" in product_ids
    assert "sofa_mismatch_armrest" not in product_ids
    assert "sofa_mismatch_legs" not in product_ids

@pytest.mark.asyncio
async def test_style_inference():
    scene_object = {"style_hint": "modern"}
    matches = [
        {"score": 0.9, "title": "modern scandinavian chair", "attributes": {"style": "scandinavian"}},
        {"score": 0.8, "title": "minimalist table", "attributes": {"style": "minimalist"}},
    ]
    dist = infer_style(scene_object, matches)
    assert dist["modern"] > 0.0
    assert dist["scandinavian"] > 0.0
    assert dist["minimalist"] > 0.0
    assert abs(sum(dist.values()) - 1.0) < 0.05

@pytest.mark.asyncio
async def test_room_composition_engine(db_session):
    clip = MockCLIPProvider()
    repo = ProductRepository(db_session)

    # Insert items
    await repo.upsert_catalog_item({
        "product_id": "p1", "title": "Sofa Economy", "category": "sofa",
        "price": 10000, "attributes": {}, "embedding": [0.1]*512, "source": "ozon"
    })
    await repo.upsert_catalog_item({
        "product_id": "p2", "title": "Sofa Premium", "category": "sofa",
        "price": 80000, "attributes": {}, "embedding": [0.2]*512, "source": "ozon"
    })
    await repo.upsert_catalog_item({
        "product_id": "p3", "title": "Chair Balanced", "category": "chair",
        "price": 5000, "attributes": {}, "embedding": [0.3]*512, "source": "wb"
    })

    scene_graph = [
        {"object_id": "obj_sofa", "type": "sofa"},
        {"object_id": "obj_chair", "type": "chair"}
    ]

    # Balanced preset
    balanced = await build_room_shopping_list(scene_graph, db_session, clip, budget_preset="balanced")
    assert len(balanced["items"]) == 2
    
    # Economy preset
    economy = await build_room_shopping_list(scene_graph, db_session, clip, budget_preset="economy")
    sofa_item = next(x for x in economy["items"] if x["object"] == "sofa")
    assert sofa_item["product_id"] == "p1"  # cheaper sofa

    # Premium preset
    premium = await build_room_shopping_list(scene_graph, db_session, clip, budget_preset="premium")
    sofa_item_prem = next(x for x in premium["items"] if x["object"] == "sofa")
    assert sofa_item_prem["product_id"] == "p2"  # expensive sofa

@pytest.mark.asyncio
async def test_affiliate_urls():
    url = "https://ozon.ru/product/12345/"
    aff_url = generate_affiliate_url(url, "ozon")
    assert "partner=roomai" in aff_url

    url_wb = "https://wildberries.ru/catalog/6789/detail.aspx"
    aff_url_wb = generate_affiliate_url(url_wb, "wb")
    assert "ref=roomai" in aff_url_wb

@pytest.mark.asyncio
async def test_feedback_loop_boost(db_session):
    repo = ProductRepository(db_session)
    await repo.upsert_catalog_item({
        "product_id": "p_boost", "title": "Boost item", "category": "sofa",
        "price": 20000, "attributes": {}, "embedding": [0.1]*512, "source": "ozon"
    })

    # Initially boost is 1.0
    initial_boost = await calculate_product_boost("p_boost", db_session)
    assert initial_boost == 1.0

    # Record clicks
    await record_user_feedback("p_boost", "click", db_session)
    await record_user_feedback("p_boost", "click", db_session)
    
    click_boost = await calculate_product_boost("p_boost", db_session)
    assert click_boost == 1.04  # 1.0 + 2 * 0.02

    # Record purchase
    await record_user_feedback("p_boost", "purchase", db_session)
    p_boost = await calculate_product_boost("p_boost", db_session)
    assert p_boost == 1.14  # 1.0 + 2 * 0.02 + 0.10

    # Record ignore penalty
    await record_user_feedback("p_boost", "ignore", db_session)
    final_boost = await calculate_product_boost("p_boost", db_session)
    assert final_boost == 1.13  # 1.14 - 0.01

@pytest.mark.asyncio
async def test_api_routes(db_session):
    # Register mock items first
    repo = ProductRepository(db_session)
    await repo.upsert_catalog_item({
        "product_id": "ozon_99821",
        "title": "Диван угловой тканевый",
        "category": "sofa",
        "price": 49900,
        "attributes": {"color": "beige", "material": "fabric"},
        "embedding": [0.1]*512,
        "source": "ozon"
    })

    # Test Ingest Endpoint directly
    ingest_payload = CatalogItemIngestDTO(
        product_id="ozon_test_ingest",
        title="Кресло велюровое",
        category="chair",
        price=15000,
        attributes=CatalogItemAttributesDTO(color="blue", material="velvet"),
        source="ozon"
    )
    
    ingest_res = await ingest_product(ingest_payload, db=db_session)
    assert ingest_res["status"] == "success"
    assert ingest_res["item"]["product_id"] == "ozon_test_ingest"

    # Test Match Endpoint directly
    match_payload = ObjectMatchRequestDTO(
        scene_object=SceneGraphObjectDTO(
            object_id="obj_sofa_12",
            type="sofa",
            color="beige",
            material="fabric"
        ),
        target_price=50000,
        top_k=2
    )

    match_res = await match_object(match_payload, db=db_session)
    assert match_res.object_id == "obj_sofa_12"
    assert len(match_res.matches) >= 1
    assert match_res.matches[0].product_id == "ozon_99821"
    assert "partner=roomai" in match_res.matches[0].affiliate_url

    # Test Compose Endpoint directly
    compose_payload = RoomCompositionRequestDTO(
        scene_graph=SceneGraphDTO(
            objects=[
                SceneGraphObjectDTO(object_id="sofa_id", type="sofa", color="beige"),
                SceneGraphObjectDTO(object_id="chair_id", type="chair", color="blue")
            ]
        ),
        budget_preset="balanced"
    )

    compose_res = await compose_room_shopping_list(compose_payload, db=db_session)
    assert compose_res.room_total_price > 0
    assert len(compose_res.items) >= 2

    # Test Feedback Endpoint directly
    feedback_payload = FeedbackRequestDTO(
        product_id="ozon_99821",
        event_type="click",
        task_id="task_123",
        object_id="obj_sofa_12",
        position=2,
        session_id="session_777"
    )

    from api.routes.products import anonymize_session
    feedback_res = await record_feedback(feedback_payload, db=db_session)
    assert feedback_res["status"] == "success"
    assert feedback_res["feedback"]["product_id"] == "ozon_99821"
    assert feedback_res["feedback"]["event_type"] == "click"
    assert feedback_res["feedback"]["position"] == 2
    assert feedback_res["feedback"]["session_id"] == anonymize_session("session_777")


@pytest.mark.asyncio
async def test_advanced_ranking_components(db_session):
    from core.product_intelligence.ranking_v2 import (
        UserIntent,
        compute_commercial_score,
        get_cold_start_bonus,
        evaluate_room_coherence,
        apply_mmr_diversity
    )

    # 1. Commercial score test
    assert compute_commercial_score({"availability": "out_of_stock"}) == 0.0
    comm_ok = compute_commercial_score({"availability": True, "margin": 0.20, "delivery_days": 2.0})
    assert comm_ok > 0.5

    # 2. Cold start bonus test
    assert get_cold_start_bonus("new_item", age_days=3.0, feedback_count=0) > 0.05
    assert get_cold_start_bonus("old_item", age_days=20.0, feedback_count=0) == 0.0
    assert get_cold_start_bonus("popular_item", age_days=3.0, feedback_count=10) == 0.0

    # 3. Room Coherence test
    candidate = {"attributes": {"style": "scandinavian", "color": "grey", "material": "fabric"}}
    selected = [
        {"style": "scandinavian", "color": "white", "material": "wood"},
        {"style": "scandinavian", "color": "grey", "material": "fabric"}
    ]
    coherence = evaluate_room_coherence(candidate, selected)
    assert coherence > 1.0  # high coherence multiplies score positively

    # 4. Diversity MMR test
    candidates = [
        {"product_id": "c1", "score": 0.9, "brand": "BrandA", "embedding": [1.0] + [0.0]*511},
        {"product_id": "c2", "score": 0.85, "brand": "BrandA", "embedding": [1.0] + [0.0]*511},  # visual and brand duplicate
        {"product_id": "c3", "score": 0.8, "brand": "BrandB", "embedding": [0.0, 1.0] + [0.0]*510}  # diverse
    ]
    diversified = apply_mmr_diversity(candidates, top_k=2, lambda_param=0.5)
    assert len(diversified) == 2
    # The second item should be c3 because c2 is too similar to c1 (visual and brand duplicate)
    assert diversified[0]["product_id"] == "c1"
    assert diversified[1]["product_id"] == "c3"

    # 5. User Intent Inference test
    # Log some feedback for session_intent
    repo = ProductRepository(db_session)
    await repo.upsert_catalog_item({
        "product_id": "p_cheap", "title": "Cheap chair", "category": "chair",
        "price": 2000, "attributes": {"style": "minimalist"}, "embedding": [0.1]*512, "source": "ozon"
    })
    
    await repo.add_feedback("p_cheap", "click", session_id="session_intent")
    await repo.add_feedback("p_cheap", "click", session_id="session_intent")

    intent = await UserIntent.infer_from_session("session_intent", db_session)
    assert intent.budget_sensitivity > 0.6
    assert "minimalist" in intent.preferred_styles


@pytest.mark.asyncio
async def test_advanced_matching_api(db_session):
    # Setup catalog items
    repo = ProductRepository(db_session)
    await repo.upsert_catalog_item({
        "product_id": "ozon_sofa_comm_1",
        "title": "Диван Ozon Премиум",
        "category": "sofa",
        "price": 80000,
        "attributes": {"color": "grey", "material": "fabric", "style": "scandinavian", "availability": True, "margin": 0.25, "delivery_days": 1.0},
        "embedding": [0.1]*512,
        "source": "ozon"
    })

    # Test Match API directly in commerce mode
    match_payload = ObjectMatchRequestDTO(
        scene_object=SceneGraphObjectDTO(
            object_id="obj_sofa_comm",
            type="sofa",
            color="grey",
            material="fabric"
        ),
        target_price=90000,
        top_k=2,
        ranking_mode="commerce",
        session_id="session_comm_123",
        lambda_diversity=0.8
    )

    res = await match_object(match_payload, db=db_session)
    assert res.object_id == "obj_sofa_comm"
    assert len(res.matches) >= 1
    assert res.matches[0].product_id == "ozon_sofa_comm_1"
    assert "fast_delivery" in res.matches[0].reason or "high_margin" in res.matches[0].reason

    # Test Compose API directly in commerce mode
    compose_payload = RoomCompositionRequestDTO(
        scene_graph=SceneGraphDTO(
            objects=[
                SceneGraphObjectDTO(object_id="sofa_id", type="sofa", color="grey"),
                SceneGraphObjectDTO(object_id="chair_id", type="chair", color="white")
            ]
        ),
        budget_preset="balanced",
        ranking_mode="commerce",
        session_id="session_comm_123"
    )

    compose_res = await compose_room_shopping_list(compose_payload, db=db_session)
    assert compose_res.room_total_price > 0


@pytest.mark.asyncio
async def test_probabilistic_and_ltr_systems(db_session):
    from core.product_intelligence.ranking_v2 import (
        build_user_embedding_profile,
        calculate_ips_weight,
        get_contextual_bandit_bonus,
        build_room_latent_state,
        estimate_conversion_probability,
        rank_by_ltr_model
    )

    # 1. IPS Debiasing
    assert calculate_ips_weight(1) == 1.0
    assert calculate_ips_weight(3) > 1.0  # discount means weight increases for lower positions

    # 2. Contextual Bandit UCB
    bonus, uncertainty = get_contextual_bandit_bonus("item_x", impressions=0, total_session_impressions=10)
    assert bonus > 0.0
    assert uncertainty == 1.0

    # 3. Room Latent State
    selected = [
        {"product_id": "p1", "color": "grey", "material": "fabric", "embedding": [0.1]*512},
        {"product_id": "p2", "color": "white", "material": "wood", "embedding": [0.2]*512}
    ]
    room_state = build_room_latent_state(selected)
    assert len(room_state.room_style_vector) == 512
    assert room_state.color_distribution["grey"] == 0.5

    # 4. Conversion estimation
    user_profile = await build_user_embedding_profile("session_test", db_session)
    p_conv = estimate_conversion_probability(0.8, user_profile, 30000, {"delivery_days": 2.0})
    assert 0.0 <= p_conv <= 1.0

    # 5. Neural LTR Rerank
    candidates = [
        {"product_id": "cand_1", "title": "Sofa LTR 1", "category": "sofa", "price": 40000, "source": "ozon", "embedding": [0.1]*512},
        {"product_id": "cand_2", "title": "Sofa LTR 2", "category": "sofa", "price": 60000, "source": "ozon", "embedding": [0.2]*512}
    ]
    ranked = await rank_by_ltr_model(candidates, user_profile, room_state)
    assert len(ranked) == 2
    assert ranked[0]["score"] > 0.0


@pytest.mark.asyncio
async def test_ltr_matching_api_integration(db_session):
    # Setup mock data
    repo = ProductRepository(db_session)
    await repo.upsert_catalog_item({
        "product_id": "ltr_sofa_target",
        "title": "Целевой диван LTR",
        "category": "sofa",
        "price": 45000,
        "attributes": {"color": "grey", "material": "fabric", "style": "modern", "availability": True, "margin": 0.20, "delivery_days": 2.0},
        "embedding": [0.1]*512,
        "source": "ozon"
    })

    # Test Match API in LTR mode
    match_payload = ObjectMatchRequestDTO(
        scene_object=SceneGraphObjectDTO(
            object_id="obj_ltr",
            type="sofa",
            color="grey"
        ),
        target_price=50000,
        top_k=2,
        ranking_mode="ltr",
        session_id="session_ltr_test",
        lambda_diversity=0.5
    )

    res = await match_object(match_payload, db=db_session)
    assert res.object_id == "obj_ltr"
    assert len(res.matches) >= 1
    assert res.matches[0].product_id == "ltr_sofa_target"
    assert any(r in res.matches[0].reason for r in ["high_conversion_likelihood", "general_match", "sponsored_recommendation", "exploration_discovery", "color_match"])

    # Test Compose API in LTR mode
    compose_payload = RoomCompositionRequestDTO(
        scene_graph=SceneGraphDTO(
            objects=[
                SceneGraphObjectDTO(object_id="sofa_id", type="sofa", color="grey"),
                SceneGraphObjectDTO(object_id="chair_id", type="chair", color="white")
            ]
        ),
        budget_preset="balanced",
        ranking_mode="ltr",
        session_id="session_ltr_test",
        lambda_diversity=0.5
    )

    compose_res = await compose_room_shopping_list(compose_payload, db=db_session)
    assert compose_res.room_total_price > 0


@pytest.mark.asyncio
async def test_deep_ltr_and_real_time_monitoring_systems(db_session):
    from core.product_intelligence.ranking_v2 import (
        DeepLTRRanker,
        LearnedRoomCompatibilityModel,
        CausalUpliftModel,
        UncertaintyPredictor,
        OnlineFeatureStore,
        MLMonitoringSystem,
        build_user_embedding_profile,
        build_room_latent_state
    )

    # 1. Room Compatibility Model
    comp_model = LearnedRoomCompatibilityModel(seed=42)
    room_state = build_room_latent_state([
        {"product_id": "p1", "embedding": [0.1]*512}
    ])
    score = comp_model.predict_compatibility([0.1]*512, room_state)
    assert 0.0 <= score <= 1.0

    # 2. Causal Uplift Model
    uplift_model = CausalUpliftModel(seed=42)
    user_profile = await build_user_embedding_profile("session_real_time", db_session)
    uplift = uplift_model.predict_uplift(user_profile, [0.2]*512)
    assert -0.2 <= uplift <= 0.25

    # 3. Uncertainty Predictor
    ranker = DeepLTRRanker(seed=42)
    var = UncertaintyPredictor.calculate_mc_dropout_variance(
        ranker.W1, user_profile, [0.1]*512, room_state
    )
    assert var >= 0.0

    # 4. Deep LTR Ranker
    candidates = [
        {"product_id": "c1", "title": "T1", "category": "sofa", "price": 10000, "source": "wb", "embedding": [0.1]*512},
        {"product_id": "c2", "title": "T2", "category": "sofa", "price": 20000, "source": "wb", "embedding": [0.2]*512}
    ]
    ranked = await ranker.rank_deep(candidates, user_profile, room_state, ranking_mode="commerce")
    assert len(ranked) == 2
    assert ranked[0]["score"] > 0.0
    assert isinstance(ranked[0]["reason"], list)

    # 5. Online Feature Store (Streaming Update)
    store = OnlineFeatureStore.get_instance()
    initial_profile = store.update_profile("session_real_time", [0.0]*512, "click")
    # Simulate a stream event (purchase of product with embedding [0.5]*512)
    updated_profile = store.update_profile("session_real_time", [0.5]*512, "purchase")
    assert updated_profile.embedding != [0.0]*512

    # 6. ML Monitoring System (Drift & Entropy)
    monitor = MLMonitoringSystem.get_instance()
    monitor.track_prediction([1.2, 0.8, 1.5], [[0.1]*512, [0.2]*512])
    entropy = monitor.calculate_entropy()
    assert entropy > 0.0
    drift = monitor.detect_drift([[0.1]*512, [0.1]*512])
    assert drift >= 0.0


@pytest.mark.asyncio
async def test_deep_ltr_matching_api_integration(db_session):
    # Setup mock item
    repo = ProductRepository(db_session)
    await repo.upsert_catalog_item({
        "product_id": "deep_sofa_target",
        "title": "Sofa Deep LTR",
        "category": "sofa",
        "price": 35000,
        "attributes": {"color": "grey", "material": "fabric", "style": "modern", "availability": True, "margin": 0.20, "delivery_days": 1.0},
        "embedding": [0.1]*512,
        "source": "wb"
    })

    # Test Match API in deep_ltr mode
    match_payload = ObjectMatchRequestDTO(
        scene_object=SceneGraphObjectDTO(
            object_id="obj_deep",
            type="sofa",
            color="grey"
        ),
        target_price=40000,
        top_k=10,
        ranking_mode="deep_ltr",
        session_id="session_deep_test",
        lambda_diversity=0.1
    )

    res = await match_object(match_payload, db=db_session)
    assert res.object_id == "obj_deep"
    assert len(res.matches) >= 1
    assert any(m.product_id == "deep_sofa_target" for m in res.matches)


@pytest.mark.asyncio
async def test_production_infrastructure_features(db_session):
    from core.product_intelligence.ranking_v2 import (
        CircuitBreaker,
        ProductionFeatureStoreClient,
        BotDetector,
        CausalUpliftReconciler,
        InferencePipelineOrchestrator,
        build_room_latent_state
    )

    # 1. Circuit Breaker test
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout_sec=0.5)
    assert cb.allow_request() is True
    cb.record_failure()
    assert cb.allow_request() is True
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.allow_request() is False
    
    # 2. Bot Detector & Click Fraud test
    detector = BotDetector()
    assert detector.detect_fraud("192.168.1.1", "Mozilla/5.0") is False
    assert detector.detect_fraud("192.168.1.1", "Googlebot/2.1") is True
    for _ in range(35):
        detector.detect_fraud("10.0.0.1", "Mozilla")
    assert detector.detect_fraud("10.0.0.1", "Mozilla") is True

    # 3. Production Feature Store Client
    fs_client = ProductionFeatureStoreClient()
    fs_client.write_offline_log({"action": "click", "product_id": "p1"})
    assert len(fs_client.offline_db) == 1
    assert fs_client.offline_db[0]["feature_version"] == "v3.1.0"

    # 4. Causal Uplift Reconciler
    reconciler = CausalUpliftReconciler()
    reconciler.attribute_conversion("sess_1", "p1", 10000, 0.1)
    assert len(reconciler.attribution_log) == 1
    assert reconciler.attribution_log[0]["attributed_revenue"] == 1000.0

    # 5. Inference Pipeline Orchestrator with Cache & Fallback
    orchestrator = InferencePipelineOrchestrator()
    orchestrator.circuit_breaker.failure_threshold = 1
    candidates = [
        {"product_id": "cand_fail_1", "title": "Sofa", "category": "sofa", "price": 10000, "source": "wb", "force_failure": True}
    ]
    room_state = build_room_latent_state([])
    
    ranked = await orchestrator.rank(candidates, "user_sess", room_state, ranking_mode="deep_ltr")
    assert len(ranked) == 1
    assert orchestrator.circuit_breaker.state == "OPEN"


