import pytest
import uuid
from decimal import Decimal
from datetime import datetime

from core.database.models import SponsorCampaignDB, SponsorProductDB, CatalogItemDB, Project as DBProject
from core.product_intelligence.sponsored import inject_sponsored_items, compute_sponsored_score, get_eligible_sponsored_products
from core.product_intelligence.visual_matching import cosine_similarity, normalize_embedding

@pytest.mark.asyncio
async def test_sponsored_injection_empty_catalog(db_session, monkeypatch):
    """
    Проверяет, что при пустом каталоге инжекция спонсорских товаров не падает,
    а возвращает исходный список без изменений.
    """
    from core.config.loader import get_config
    config = get_config()
    monkeypatch.setitem(config.config_dict["app"], "env", "local")

    project_id = str(uuid.uuid4())
    db_session.add(DBProject(id=project_id, name="Empty Catalog Project"))
    await db_session.commit()

    ranked_items = [
        {
            "product_id": "natural_1",
            "category": "sofa",
            "visual_score": 0.8,
            "attribute_score": 0.7,
            "score": 0.75
        }
    ]

    # Вызываем инжекцию на пустой базе (кампаний нет)
    result = await inject_sponsored_items(ranked_items, db_session)
    assert len(result) == 1
    assert result[0]["product_id"] == "natural_1"
    assert "is_sponsored" not in result[0]

@pytest.mark.asyncio
async def test_sponsored_score_calculation():
    """
    Проверяет корректность расчета sponsored score:
    - При низком визуальном скоре (gate) оценка штрафуется.
    - Приоритет и ставки увеличивают оценку линейно.
    """
    # 1. Хороший матч
    score1 = compute_sponsored_score(bid_per_click=100, priority_weight=5, visual_score=0.9, style_match=0.8)
    # 2. Плохой визуальный матч (визуальный скор 0.3 < 0.55) -> должен сработать relevance_gate
    score2 = compute_sponsored_score(bid_per_click=100, priority_weight=5, visual_score=0.3, style_match=0.8)

    assert score1 > score2
    assert score2 < (100 * 5) # Скор опустился из-за relevance_gate

@pytest.mark.asyncio
async def test_sponsored_injection_prioritization(db_session, monkeypatch):
    """
    Проверяет, что при наличии нескольких спонсорских кампаний инжектируется
    товар с максимальной ставкой bid_per_click.
    """
    from core.config.loader import get_config
    config = get_config()
    monkeypatch.setitem(config.config_dict["app"], "env", "local")

    # Добавляем каталог
    item1 = CatalogItemDB(product_id="sp_1", title="Cheap Sofa", category="sofa", price=Decimal("1000.0"), source="partner_a")
    item2 = CatalogItemDB(product_id="sp_2", title="Expensive Sofa", category="sofa", price=Decimal("2000.0"), source="partner_b")
    db_session.add(item1)
    db_session.add(item2)

    # Кампания 1: Низкая ставка
    camp1 = SponsorCampaignDB(campaign_id="camp_low", partner_name="Partner Low", category_target="sofa", bid_per_click=10, priority_weight=1, status="active")
    sp1 = SponsorProductDB(product_id="sp_1", campaign_id="camp_low")
    # Кампания 2: Высокая ставка
    camp2 = SponsorCampaignDB(campaign_id="camp_high", partner_name="Partner High", category_target="sofa", bid_per_click=50, priority_weight=1, status="active")
    sp2 = SponsorProductDB(product_id="sp_2", campaign_id="camp_high")

    db_session.add(camp1)
    db_session.add(sp1)
    db_session.add(camp2)
    db_session.add(sp2)
    await db_session.commit()

    ranked_items = [
        {"product_id": "natural_1", "category": "sofa", "visual_score": 0.8, "attribute_score": 0.8, "score": 0.8},
        {"product_id": "natural_2", "category": "sofa", "visual_score": 0.7, "attribute_score": 0.7, "score": 0.7},
        {"product_id": "natural_3", "category": "sofa", "visual_score": 0.6, "attribute_score": 0.6, "score": 0.6}
    ]

    # Должен замениться элемент на позиции 2 (индекс 2)
    result = await inject_sponsored_items(ranked_items, db_session, replace_from_position=2)
    assert result[2]["is_sponsored"] is True
    # Выбран товар с высокой ставкой
    assert result[2]["product_id"] == "sp_2"
    assert result[2]["partner_name"] == "Partner High"

@pytest.mark.asyncio
async def test_visual_matching_dimension_mismatch():
    """
    Проверяет, что при несовпадении размерностей эмбеддингов визуальный матчинг
    не падает с IndexError/ValueError, а возвращает корректный fallback (0.0).
    """
    v1 = [0.1, 0.2]
    v2 = [0.1, 0.2, 0.3, 0.4]
    
    # Не должно упасть с ValueError
    score = cosine_similarity(v1, v2)
    assert score == 0.0

    # Пустые векторы
    assert cosine_similarity([], v2) == 0.0
    assert normalize_embedding([]) == []
