import pytest
import uuid
from decimal import Decimal
from core.database.models import SponsorCampaignDB, SponsorProductDB, CatalogItemDB, Project as DBProject
from core.product_intelligence.sponsored import inject_sponsored_items


@pytest.mark.asyncio
async def test_sponsored_injection_thresholds_in_production(db_session, monkeypatch):
    """
    SCENARIO 12: Проверка порогов min_visual / min_style в sponsored.py в production-окружении.
    - В проде пороги должны быть 0.75. Товары ниже этого порога не должны вытеснять органику.
    """
    # 1. Принудительно устанавливаем окружение в "production"
    from core.config.loader import get_config
    config = get_config()
    monkeypatch.setitem(config.config_dict, "app", {"env": "production"})

    # 2. Наполняем БД спонсорскими товарами
    item1 = CatalogItemDB(product_id="sp_sofa", title="Sponsor Sofa", category="sofa", price=Decimal("1500.0"), source="partner_a")
    db_session.add(item1)

    camp = SponsorCampaignDB(
        campaign_id="camp_sofa",
        partner_name="Partner Sofa",
        category_target="sofa",
        bid_per_click=100,
        priority_weight=1,
        status="active"
    )
    sp = SponsorProductDB(product_id="sp_sofa", campaign_id="camp_sofa")
    db_session.add(camp)
    db_session.add(sp)
    await db_session.commit()

    # 3. Тестируем кандидат с низким матчем (0.60, что ниже нового 0.75, но выше старого 0.55/0.60)
    ranked_items_low = [
        {"product_id": "natural_1", "category": "sofa", "visual_score": 0.8, "attribute_score": 0.8, "score": 0.8},
        {"product_id": "natural_2", "category": "sofa", "visual_score": 0.7, "attribute_score": 0.7, "score": 0.7},
        {"product_id": "natural_3", "category": "sofa", "visual_score": 0.6, "attribute_score": 0.6, "score": 0.6}
    ]

    # Вызываем инжекцию. Ожидаем, что элемент на позиции 2 НЕ заменится, так как его скор 0.60 < 0.75
    result_low = await inject_sponsored_items(ranked_items_low, db_session, replace_from_position=2)
    assert "is_sponsored" not in result_low[2], "Sponsored item should not be injected when scores are below 0.75 in production"
    assert result_low[2]["product_id"] == "natural_3"

    # 4. Тестируем кандидат с высоким матчем (0.80, что выше 0.75)
    ranked_items_high = [
        {"product_id": "natural_1", "category": "sofa", "visual_score": 0.8, "attribute_score": 0.8, "score": 0.8},
        {"product_id": "natural_2", "category": "sofa", "visual_score": 0.7, "attribute_score": 0.7, "score": 0.7},
        {"product_id": "natural_3", "category": "sofa", "visual_score": 0.8, "attribute_score": 0.8, "score": 0.6}
    ]

    # Вызываем инжекцию. Ожидаем, что элемент на позиции 2 заменится, так как его скор 0.80 >= 0.75
    result_high = await inject_sponsored_items(ranked_items_high, db_session, replace_from_position=2)
    assert result_high[2].get("is_sponsored") is True, "Sponsored item should be injected when scores are at or above 0.75 in production"
    assert result_high[2]["product_id"] == "sp_sofa"
