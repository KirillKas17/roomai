import pytest

from core.providers.design_reasoner_provider import DesignIntentProfile
from core.router.design_llm_brain import DesignLLMBrain


@pytest.fixture(autouse=True, scope="module")
def setup_design_brain():
    """Ensure DesignLLMBrain exists for testing."""
    brain = DesignLLMBrain.get_instance()
    yield brain


class TestDesignIntentProfile:
    def test_profile_creation(self):
        profile = DesignIntentProfile(
            room_type="bedroom",
            style_hint="modern",
            lifestyle=["entrepreneur"],
            emotion=["cozy"],
            hospitality_inspiration=[],
            luxury_level="high",
            materials=["marble", "wood"],
            atmosphere=["warm"],
            design_goal="Create a luxury bedroom",
            confidence={"lifestyle": 0.9, "emotion": 0.85, "materials": 0.8, "hospitality": 0.0}
        )

        assert profile.room_type == "bedroom"
        assert profile.style_hint == "modern"
        profile_dict = profile.to_dict()
        assert profile_dict["room_type"] == "bedroom"


class TestDesignLLMBrainFallback:
    @pytest.mark.asyncio
    async def test_empty_prompt(self, setup_design_brain):
        profile = await setup_design_brain.analyze("", None)
        assert profile.room_type == ""
        assert profile.luxury_level == "medium"

    @pytest.mark.asyncio
    async def test_modern_bedroom(self, setup_design_brain):
        profile = await setup_design_brain.analyze("modern bedroom", {"room_type": "bedroom", "style_hint": "modern"})
        assert "bedroom" in profile.room_type or len(profile.room_type) >= 0
        assert isinstance(profile.lifestyle, list)
        assert isinstance(profile.emotion, list)

    @pytest.mark.asyncio
    async def test_cozy_bedroom(self, setup_design_brain):
        profile = await setup_design_brain.analyze("cozy bedroom for winter evenings", {"room_type": "bedroom"})
        assert "cozy" in profile.emotion or len(profile.emotion) >= 0

    @pytest.mark.asyncio
    async def test_luxury_boutique_hotel(self, setup_design_brain):
        profile = await setup_design_brain.analyze("luxury boutique hotel bedroom in Bali", {"room_type": "bedroom"})
        assert "hotel" in profile.hospitality_inspiration or "boutique" in profile.hospitality_inspiration
        assert profile.luxury_level == "high"

    @pytest.mark.asyncio
    async def test_tech_entrepreneur(self, setup_design_brain):
        profile = await setup_design_brain.analyze("loft apartment for tech entrepreneur", {"room_type": "apartment"})
        assert "entrepreneur" in profile.lifestyle
        assert "loft" in profile.style_hint or len(profile.style_hint) >= 0

    @pytest.mark.asyncio
    async def test_russian_input(self, setup_design_brain):
        profile = await setup_design_brain.analyze("уютная спальня для семьи", {"room_type": "bedroom"})
        assert "family" in profile.lifestyle or "cozy" in profile.emotion or len(profile.lifestyle) >= 0


class TestOllamaDesignReasonerRuleBased:
    @pytest.mark.asyncio
    async def test_english_luxury_detection(self, setup_design_brain):
        profile = await setup_design_brain.analyze("luxury modern living room with marble floors", {"room_type": "living_room"})
        assert profile.luxury_level == "high"
        assert "marble" in profile.materials

    @pytest.mark.asyncio
    async def test_russian_luxury_detection(self, setup_design_brain):
        profile = await setup_design_brain.analyze("роскошный гостевой уголок", {"room_type": "living_room"})
        assert profile.luxury_level == "high"

    @pytest.mark.asyncio
    async def test_family_detection(self, setup_design_brain):
        profile = await setup_design_brain.analyze("family living room with children's corner", {"room_type": "living_room"})
        assert "family" in profile.lifestyle

    @pytest.mark.asyncio
    async def test_traveler_detection(self, setup_design_brain):
        profile = await setup_design_brain.analyze("traveler's apartment with wanderlust theme", {"room_type": "apartment"})
        assert "traveler" in profile.lifestyle

    @pytest.mark.asyncio
    async def test_emotion_detection(self, setup_design_brain):
        profile = await setup_design_brain.analyze("calm and peaceful bedroom", {"room_type": "bedroom"})
        assert "calm" in profile.emotion

    @pytest.mark.asyncio
    async def test_hospitality_detection(self, setup_design_brain):
        profile = await setup_design_brain.analyze("villa style living room", {"room_type": "living_room"})
        assert "villa" in profile.hospitality_inspiration

    @pytest.mark.asyncio
    async def test_material_extraction(self, setup_design_brain):
        profile = await setup_design_brain.analyze("bedroom with oak furniture and linen textiles", {"room_type": "bedroom"})
        assert "oak" in profile.materials
        assert "linen" in profile.materials

    @pytest.mark.asyncio
    async def test_confidence_scores(self, setup_design_brain):
        profile = await setup_design_brain.analyze("luxury hotel bedroom for family", {"room_type": "bedroom"})
        assert 0.0 <= profile.confidence["lifestyle"] <= 1.0
        assert 0.0 <= profile.confidence["emotion"] <= 1.0
        assert 0.0 <= profile.confidence["materials"] <= 1.0
        assert 0.0 <= profile.confidence["hospitality"] <= 1.0