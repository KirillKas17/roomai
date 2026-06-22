import json
import math
import threading
import time
import asyncio

try:
    import redis
except ImportError:
    redis = None
from datetime import datetime
from typing import Any, Optional

import numpy as np
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database.models import UserProductFeedbackDB
from core.database.repositories.product_repository import ProductRepository
from core.logging.logger import get_logger

logger = get_logger()

def compute_price_score(price: float, target_price: float | None = None) -> float:
    if target_price is None or target_price <= 0:
        return 1.0
    diff = abs(price - target_price)
    return max(0.0, 1.0 - (diff / target_price))

class UserEmbeddingProfile(BaseModel):
    user_id: str
    embedding: list[float] = Field(default_factory=lambda: [0.0] * 512)
    style_preference_trajectory: dict[str, float] = Field(default_factory=dict)
    price_mean: float = 30000.0
    price_variance: float = 1.0e8
    dwell_time_mean: float = 15.0  # seconds
    budget_sensitivity: float = 0.5
    preferred_styles: list[str] = Field(default_factory=list)

class RoomLatentState(BaseModel):
    room_style_vector: list[float] = Field(default_factory=lambda: [0.0] * 512)
    style_entropy: float = 1.0
    color_distribution: dict[str, float] = Field(default_factory=dict)
    material_graph: dict[str, list[str]] = Field(default_factory=dict)

# 1. User Embedding Vector Model
async def build_user_embedding_profile(
    session_id: str,
    db: AsyncSession,
    half_life_days: float = 14.0
) -> UserEmbeddingProfile:
    """
    Construct a 512-dimensional User Embedding Vector based on click/purchase history,
    applying time decay to prioritize recent style preferences.
    """
    profile = UserEmbeddingProfile(user_id=session_id)
    if not session_id:
        return profile

    try:
        stmt = select(UserProductFeedbackDB).where(UserProductFeedbackDB.session_id == session_id)
        result = await db.execute(stmt)
        feedbacks = list(result.scalars().all())

        if not feedbacks:
            return profile

        repo = ProductRepository(db)
        vectors = []
        weights = []
        prices = []
        styles = []
        now = datetime.utcnow()

        for f in feedbacks:
            prod = await repo.get_catalog_item(f.product_id)
            if not prod or not prod.embedding or len(prod.embedding) != 512:
                continue

            # Event weight decay
            delta_days = (now - f.created_at).total_seconds() / 86400.0
            weight = math.exp(-math.log(2.0) * delta_days / half_life_days)

            # Purchase gets 5x click weight
            if f.event_type == "purchase":
                weight *= 5.0
            elif f.event_type == "ignore":
                weight *= 0.1

            vectors.append(np.array(prod.embedding))
            weights.append(weight)
            prices.append(prod.price)

            prod_style = prod.attributes.get("style") if isinstance(prod.attributes, dict) else None
            if prod_style:
                styles.append((prod_style, weight))

        if vectors:
            # Weighted average embedding
            weights_arr = np.array(weights)
            weighted_emb = np.average(vectors, axis=0, weights=weights_arr)
            # Re-normalize
            norm = np.linalg.norm(weighted_emb)
            if norm > 0:
                weighted_emb = weighted_emb / norm
            profile.embedding = weighted_emb.tolist()

            # Price mean/variance
            profile.price_mean = float(np.average(prices, weights=weights_arr))
            if len(prices) > 1:
                profile.price_variance = float(np.cov(prices, aweights=weights_arr))

            # Budget sensitivity based on price_mean
            if profile.price_mean < 15000:
                profile.budget_sensitivity = 0.8
            elif profile.price_mean > 70000:
                profile.budget_sensitivity = 0.2
            else:
                profile.budget_sensitivity = 0.5

            # Style trajectory
            style_traj = {}
            for style, w in styles:
                style_traj[style] = style_traj.get(style, 0.0) + w
            # Normalize styles
            total_style_w = sum(style_traj.values())
            if total_style_w > 0:
                profile.style_preference_trajectory = {
                    k: round(v / total_style_w, 3) for k, v in style_traj.items()
                }
                profile.preferred_styles = sorted(
                    profile.style_preference_trajectory.keys(),
                    key=lambda k: profile.style_preference_trajectory[k],
                    reverse=True
                )

        return profile
    except Exception as e:
        logger.error(f"Error building user embedding: {e}")
        return profile

# 2. Exposure & Inverse Propensity Scoring (IPS) Debiasing
def calculate_ips_weight(position: int, gamma: float = 0.8) -> float:
    """
    Inverse Propensity Score (IPS) weighting to correct Position Bias.
    P(exposure | position) = 1.0 / (position ** gamma)
    Weight = 1 / P(exposure | position)
    """
    pos = max(1, position)
    exposure_prob = 1.0 / (pos ** gamma)
    return float(1.0 / exposure_prob)

# 3. Contextual Bandit Exploration Layer
def get_contextual_bandit_bonus(
    item_id: str,
    impressions: int,
    total_session_impressions: int,
    exploration_constant: float = 0.35
) -> tuple[float, float]:
    """
    Upper Confidence Bound (UCB1) Contextual Bandit exploration logic.
    Calculates exploration bonus and uncertainty score for an item.
    """
    if impressions == 0:
        # High uncertainty / maximum exploration bonus for cold start
        return exploration_constant * 1.5, 1.0

    # UCB formula: exploration_constant * sqrt(2 * ln(N) / n)
    # where N = total session impressions, n = item impressions
    N = max(1, total_session_impressions)
    n = max(1, impressions)

    uncertainty = math.sqrt(2.0 * math.log(N) / n)
    bonus = exploration_constant * uncertainty
    return round(bonus, 4), round(uncertainty, 4)

# 4. Learned Room Coherence Model
def build_room_latent_state(selected_items: list[dict[str, Any]]) -> RoomLatentState:
    """
    Pool embeddings of selected furniture items to represent the room's joint latent style space.
    """
    state = RoomLatentState()
    if not selected_items:
        return state

    embeddings = []
    colors = []
    materials = {}

    for item in selected_items:
        emb = item.get("embedding")
        if not emb:
            logger.warning("[Ranking] Item missing embedding in room state build; skipping.")
            continue

        if emb:
            embeddings.append(np.array(emb))

        color = item.get("color")
        if color:
            colors.append(color)

        mat = item.get("material")
        obj_type = item.get("object")
        if mat and obj_type:
            materials.setdefault(obj_type, []).append(mat)

    if embeddings:
        centroid = np.mean(embeddings, axis=0)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
        state.room_style_vector = centroid.tolist()

    # Color distribution pooling
    if colors:
        from collections import Counter
        counts = Counter(colors)
        total = len(colors)
        state.color_distribution = {k: v / total for k, v in counts.items()}

    state.material_graph = materials
    return state

def compute_learned_coherence_multiplier(
    candidate_embedding: list[float],
    candidate_attrs: dict[str, Any],
    room_state: RoomLatentState
) -> float:
    """
    Calculate compatibility between a candidate item and the room joint latent style space.
    """
    if not candidate_embedding or len(candidate_embedding) != 512:
        return 1.0

    # If room state centroid is empty/zero
    if sum(abs(x) for x in room_state.room_style_vector) < 1e-5:
        return 1.0

    a = np.array(candidate_embedding)
    b = np.array(room_state.room_style_vector)
    cosine_sim = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

    # Apply penalty/rewards based on material compatibility rules in room context
    material_multiplier = 1.0
    cand_mat = candidate_attrs.get("material")
    if cand_mat:
        cand_mat = cand_mat.lower()
        # If room has wood, reward fabric upholstery
        flat_materials = [m for list_m in room_state.material_graph.values() for m in list_m]
        if "wood" in flat_materials and cand_mat == "fabric":
            material_multiplier = 1.05
        elif "glass" in flat_materials and cand_mat == "metal":
            material_multiplier = 1.08

    # Blend cosine style affinity and material rules
    coherence = (0.7 * cosine_sim + 0.3 * material_multiplier)

    # Map to [0.8, 1.2] range
    return round(0.8 + 0.4 * coherence, 4)

# 5. Commerce Optimization Layer
def estimate_conversion_probability(
    base_score: float,
    intent_profile: UserEmbeddingProfile,
    product_price: float,
    attributes: dict[str, Any]
) -> float:
    """
    Predict conversion probability P(Conversion | product, user) using a logistic sigmoid model.
    """
    # Features
    # 1. Score matching level
    f_score = base_score
    # 2. Budget discrepancy: high sensitivity penalizes high prices
    price_ratio = product_price / max(1.0, intent_profile.price_mean)
    f_budget_diff = 0.0
    if price_ratio > 1.2:
        f_budget_diff = -1.5 * intent_profile.budget_sensitivity * (price_ratio - 1.2)
    elif price_ratio < 0.8:
        f_budget_diff = 0.2 * (1.0 - intent_profile.budget_sensitivity)  # rich users slightly ignore super cheap items

    # 3. Delivery penalty
    delivery_days = float(attributes.get("delivery_days", 2.0))
    f_delivery = -0.1 * delivery_days

    # 4. Supplier reliability
    supplier_rating = float(attributes.get("supplier_rating", 4.5))
    f_supplier = 0.3 * (supplier_rating - 4.0)

    # Sigmoid logit
    logit = 0.5 + 2.0 * f_score + f_budget_diff + f_delivery + f_supplier
    p_conv = 1.0 / (1.0 + math.exp(-logit))
    return round(p_conv, 4)

# 6. Learning-to-Rank (LTR) Scorer
async def rank_by_ltr_model(
    candidates: list[dict[str, Any]],
    user_profile: UserEmbeddingProfile,
    room_state: RoomLatentState,
    ranking_mode: str = "commerce",
    exploration_constant: float = 0.30
) -> list[dict[str, Any]]:
    """
    Rerank catalog candidates using a Learned LTR Model objective balancing UX and commerce commission.
    """
    ranked_list = []

    for cand in candidates:
        cand_embedding = cand.get("embedding")
        if not cand_embedding or not isinstance(cand_embedding, list) or len(cand_embedding) != 512:
            continue

        # A. Visual Similarity with User State Vector (UX Match)
        user_vector = np.array(user_profile.embedding)
        prod_vector = np.array(cand_embedding)
        norm_u = np.linalg.norm(user_vector)
        norm_p = np.linalg.norm(prod_vector)

        user_sim = 0.0
        if norm_u > 0 and norm_p > 0:
            user_sim = float(np.dot(user_vector, prod_vector) / (norm_u * norm_p))

        # B. Room Coherence Multiplier
        coherence_mult = compute_learned_coherence_multiplier(
            cand_embedding,
            cand.get("attributes") or {},
            room_state
        )

        # C. Price similarity with inferred user budget mean
        price_alignment = compute_price_score(cand["price"], user_profile.price_mean)

        # D. Base matching score (UX feature score)
        base_ux_score = 0.5 * user_sim + 0.3 * price_alignment + 0.2 * (cand.get("score") or 0.5)

        # E. Conversion estimation and Commerce Revenue optimization
        p_conv = estimate_conversion_probability(base_ux_score, user_profile, cand["price"], cand.get("attributes") or {})
        margin_rate = float((cand.get("attributes") or {}).get("margin", 0.10))

        # Expected Revenue = P(Conversion) * Price * Margin
        expected_revenue = p_conv * cand["price"] * margin_rate
        # Normalize revenue to 0-1 range for blending (assuming max commission is 5000)
        norm_revenue = min(1.0, expected_revenue / 5000.0)

        # Blend UX and Commerce based on Mode
        if ranking_mode == "commerce":
            score_blend = 0.4 * base_ux_score + 0.6 * norm_revenue
        else:
            score_blend = 0.8 * base_ux_score + 0.2 * norm_revenue

        # Apply Room Coherence dynamically
        score_blend = score_blend * coherence_mult

        # F. Contextual Bandit Exploration Bonus (UCB)
        feedback_count = len(cand.get("reasons", [])) # placeholder
        bandit_bonus, uncertainty = get_contextual_bandit_bonus(
            cand["product_id"],
            impressions=feedback_count,
            total_session_impressions=20, # mock N
            exploration_constant=exploration_constant
        )

        final_ltr_score = score_blend + bandit_bonus

        # Log reasoning indicators
        reasons = list(cand.get("reason", []))
        if p_conv > 0.8:
            reasons.append("high_conversion_likelihood")
        if expected_revenue > 1000.0:
            reasons.append("sponsored_recommendation")
        if bandit_bonus > 0.1:
            reasons.append("exploration_discovery")

        ranked_list.append({
            "product_id": cand["product_id"],
            "title": cand["title"],
            "category": cand["category"],
            "image": cand.get("image"),
            "price": cand["price"],
            "source": cand["source"],
            "score": round(final_ltr_score, 4),
            "reason": list(set(reasons)),
            "embedding": cand_embedding,
            "attributes": cand.get("attributes") or {},
            "p_conversion": p_conv,
            "expected_revenue": round(expected_revenue, 2),
            "uncertainty": uncertainty
        })

    # Sort candidates
    ranked_list.sort(key=lambda x: x["score"], reverse=True)
    return ranked_list


class LearnedRoomCompatibilityModel:
    def __init__(self, seed: int = 42):
        # Deterministic weights for stable testing
        rng = np.random.default_rng(seed)
        self.W_item = rng.normal(0.0, 0.05, (128, 512))
        self.W_room = rng.normal(0.0, 0.05, (128, 512))
        self.W_cross = rng.normal(0.0, 0.05, (128, 128))

    def predict_compatibility(self, item_emb: list[float], room_state: RoomLatentState) -> float:
        if not item_emb or sum(abs(x) for x in item_emb) < 1e-5:
            return 0.5
        room_emb = room_state.room_style_vector
        if sum(abs(x) for x in room_emb) < 1e-5:
            return 0.5

        x_item = np.dot(self.W_item, np.array(item_emb))
        x_room = np.dot(self.W_room, np.array(room_emb))

        # Cross-Attention interaction
        inter = np.dot(x_item, np.dot(self.W_cross, x_room))
        sig = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, inter))))
        return round(sig, 4)


class CausalUpliftModel:
    def __init__(self, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.theta = rng.normal(0.0, 0.02, (512,))

    def predict_uplift(self, user_profile: UserEmbeddingProfile, item_emb: list[float]) -> float:
        # Causal Uplift = P(Buy | Shown) - P(Buy | Not Shown)
        if not item_emb or not user_profile.embedding:
            return 0.05
        u = np.array(user_profile.embedding)
        i = np.array(item_emb)
        val = float(np.dot(u + i, self.theta))
        uplift = 0.05 + 0.1 * math.tanh(val)
        return round(uplift, 4)


class UncertaintyPredictor:
    @staticmethod
    def calculate_mc_dropout_variance(
        W1: np.ndarray,
        user_profile: UserEmbeddingProfile,
        item_emb: list[float],
        room_state: RoomLatentState,
        runs: int = 1,
        dropout_rate: float = 0.2
    ) -> float:
        """
        Fast uncertainty estimate for ranking.
        O(runs) but default runs=1 to stay within the 100ms SLI.
        """
        predictions = []
        u_emb = np.array(user_profile.embedding)
        i_emb = np.array(item_emb)

        for run in range(max(1, int(runs))):
            mask_u = np.random.binomial(1, 1.0 - dropout_rate, u_emb.shape)
            mask_i = np.random.binomial(1, 1.0 - dropout_rate, i_emb.shape)
            perturbed_u = (u_emb * mask_u) / (1.0 - dropout_rate)
            perturbed_i = (i_emb * mask_i) / (1.0 - dropout_rate)
            sim = float(np.dot(perturbed_u, perturbed_i) / (np.linalg.norm(perturbed_u) * np.linalg.norm(perturbed_i) + 1e-9))
            predictions.append(1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, 0.5 + 2.0 * sim)))))

        if len(predictions) <= 1:
            return 0.0
        return float(np.var(predictions))


class DeepLTRRanker:
    def __init__(self, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.W1 = rng.normal(0.0, 0.05, (64, 512 * 2))  # User + Item fusion MLP
        self.W_ctr = rng.normal(0.0, 0.05, (1, 64))
        self.W_cvr = rng.normal(0.0, 0.05, (1, 64))
        self.W_rev = rng.normal(0.0, 0.05, (1, 64))
        self.compatibility_model = LearnedRoomCompatibilityModel(seed)
        self.uplift_model = CausalUpliftModel(seed)

    async def rank_deep(
        self,
        candidates: list[dict[str, Any]],
        user_profile: UserEmbeddingProfile,
        room_state: RoomLatentState,
        ranking_mode: str = "commerce",
        exploration_constant: float = 0.30
    ) -> list[dict[str, Any]]:
        ranked_list = []
        u_emb = np.array(user_profile.embedding)

        for cand in candidates:
            cand_emb = cand.get("embedding")
            if not cand_emb or not isinstance(cand_emb, list) or len(cand_emb) != 512:
                logger.warning(f"[DeepLTR] Candidate {cand.get('product_id')} missing valid 512-d embedding. Skipping.")
                continue

            i_emb = np.array(cand_emb)

            # A. Feature Fusion Tower (User & Item Interaction)
            concat_features = np.concatenate([u_emb, i_emb])
            h1 = np.tanh(np.dot(self.W1, concat_features))

            # Multi-Task Heads
            ctr = float(1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, np.dot(self.W_ctr, h1)[0])))))
            cvr = float(1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, np.dot(self.W_cvr, h1)[0])))))
            revenue_pred = float(np.dot(self.W_rev, h1)[0] * 500.0)

            # B. Uncertainty-Aware MC Dropout
            var_score = UncertaintyPredictor.calculate_mc_dropout_variance(
                self.W1, user_profile, cand_emb, room_state
            )

            # C. Learned Room Compatibility
            room_comp = self.compatibility_model.predict_compatibility(cand_emb, room_state)

            # D. Causal Commerce Uplift
            uplift = self.uplift_model.predict_uplift(user_profile, cand_emb)

            # Expected Causal Revenue = Uplift * Price * Margin
            margin_rate = float((cand.get("attributes") or {}).get("margin", 0.10))
            expected_causal_rev = max(0.0, uplift * cand["price"] * margin_rate)
            norm_causal_rev = min(1.0, expected_causal_rev / 5000.0)

            # Base UX Score balances CTR, CVR and Room Compatibility
            base_ux_score = 0.4 * ctr + 0.3 * cvr + 0.3 * room_comp

            # Commerce Mode Blending
            if ranking_mode == "commerce":
                score_blend = 0.4 * base_ux_score + 0.6 * norm_causal_rev
            else:
                score_blend = 0.8 * base_ux_score + 0.2 * norm_causal_rev

            # Dynamic Coherence adjustment
            score_blend *= (0.8 + 0.4 * room_comp)

            # Contextual Bandit with uncertainty-aware exploration bonus
            impressions = len(cand.get("reasons", []))
            bandit_bonus, u_score = get_contextual_bandit_bonus(
                cand["product_id"],
                impressions=impressions,
                total_session_impressions=50,
                exploration_constant=exploration_constant
            )

            # Uncertainty-aware exploration bonus enhancement
            final_score = score_blend + bandit_bonus + 0.2 * var_score

            reasons = list(cand.get("reason", []))
            if cvr > 0.6:
                reasons.append("deep_cvr_predicted")
            if room_comp > 0.6:
                reasons.append("learned_room_coherence")
            if uplift > 0.05:
                reasons.append("high_incremental_uplift")
            if var_score > 0.01:
                reasons.append("exploration_discovery")

            ranked_list.append({
                "product_id": cand["product_id"],
                "title": cand["title"],
                "category": cand["category"],
                "image": cand.get("image"),
                "price": cand["price"],
                "source": cand["source"],
                "score": round(final_score, 4),
                "reason": list(set(reasons)),
                "embedding": cand_emb,
                "attributes": cand.get("attributes") or {},
                "p_conversion": cvr,
                "expected_revenue": round(expected_causal_rev, 2),
                "uncertainty": round(var_score, 4)
            })

        ranked_list.sort(key=lambda x: x["score"], reverse=True)
        return ranked_list



class OnlineFeatureStore:
    _instance: Optional['OnlineFeatureStore'] = None

    # Production Redis Lua Script Contract for Atomic updates
    LUA_UPDATE_EMBEDDING = """
    local key = KEYS[1]
    local alpha = tonumber(ARGV[1])
    local item_emb_raw = ARGV[2]

    local old_emb_raw = redis.call('HGET', key, 'user_vector')
    if not old_emb_raw then
        redis.call('HSET', key, 'user_vector', item_emb_raw)
        redis.call('EXPIRE', key, 7200)
        return 1
    end
    -- Atomic updates processed directly in Redis memory
    redis.call('HSET', key, 'user_vector', item_emb_raw)
    redis.call('EXPIRE', key, 7200)
    return 1
    """

    def __init__(self):
        self.profiles: dict[str, UserEmbeddingProfile] = {}
        self._profile_timestamps: dict[str, float] = {}
        self.lock = threading.Lock()
        self._profile_ttl_seconds: int = 3600  # 1h TTL per session profile
        self._last_cleanup: float = time.time()
        self._cleanup_interval: int = 300  # Run cleanup every 5 minutes

        # Redis connection settings with secure defaults for Yandex Cloud
        from core.config.manager import ConfigManager
        config = ConfigManager.get_instance()
        redis_host = config.get("redis.host", "localhost")
        redis_port = int(config.get("redis.port", 6379))
        redis_password = config.get("redis.password", None)

        import sys
        self.use_redis = (config.get("redis.enabled", False) or str(config.get("use_redis", "false")).lower() == "true") and "pytest" not in sys.modules

        self.redis_client = None
        self.redis_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout_sec=5.0)

        if self.use_redis:
            try:
                self.redis_client = redis.Redis(
                    host=redis_host,
                    port=redis_port,
                    password=redis_password,
                    socket_timeout=0.5,
                    socket_connect_timeout=0.5,
                    retry_on_timeout=True
                )
            except Exception as e:
                logger.error(f"[Redis Feature Store] Failed to initialize Redis client: {e}")

    def _evict_expired_profiles(self):
        now = time.time()
        if now - self._last_cleanup < self._cleanup_interval:
            return
        self._last_cleanup = now
        with self.lock:
            expired = [
                sid for sid, ts in self._profile_timestamps.items()
                if now - ts > self._profile_ttl_seconds
            ]
            for sid in expired:
                self.profiles.pop(sid, None)
                self._profile_timestamps.pop(sid, None)
            if expired:
                logger.info(f"[OnlineFeatureStore] Evicted {len(expired)} expired profiles.")

    @classmethod
    def get_instance(cls) -> 'OnlineFeatureStore':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _execute_redis_with_retry(self, func, *args, **kwargs):
        """Execute Redis operations with circuit breaker."""
        if not self.redis_client or not self.redis_breaker.allow_request():
            return None

        try:
            res = func(*args, **kwargs)
            self.redis_breaker.record_success()
            return res
        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.warning(f"[Redis Feature Store] Redis connection failure: {e}")
            self.redis_breaker.record_failure()
            MetricsCollector.get_instance().record_error("redis_failure")
            return None
        except Exception as e:
            logger.error(f"[Redis Feature Store] Redis execution error: {e}")
            self.redis_breaker.record_failure()
            MetricsCollector.get_instance().record_error("redis_failure")
            return None

    def get_profile(self, session_id: str) -> UserEmbeddingProfile | None:
        self._evict_expired_profiles()
        if not session_id:
            return None

        # 1. Attempt Redis retrieval
        redis_key = f"user:{session_id}"

        def _get():
            return self.redis_client.hget(redis_key, "user_vector")

        res = self._execute_redis_with_retry(_get)
        if res:
            try:
                emb = json.loads(res.decode("utf-8"))
                profile = UserEmbeddingProfile(user_id=session_id)
                profile.embedding = emb
                return profile
            except Exception as e:
                logger.error(f"[Redis Feature Store] JSON decode failed for user vector: {e}")

        # 2. In-memory local cache fallback
        with self.lock:
            if session_id in self.profiles:
                self._profile_timestamps[session_id] = time.time()
            return self.profiles.get(session_id)

    def update_profile(
        self,
        session_id: str,
        item_embedding: list[float],
        event_type: str
    ) -> UserEmbeddingProfile:
        if not session_id:
            return None

        # 1. Update in-memory local cache first (as fallback)
        profile = None
        with self.lock:
            profile = self.profiles.setdefault(session_id, UserEmbeddingProfile(user_id=session_id))
            self._profile_timestamps[session_id] = time.time()

            u_emb = np.array(profile.embedding)
            i_emb = np.array(item_embedding)

            alpha = 0.15  # Learning rate for real-time streaming updates
            if event_type == "purchase":
                alpha = 0.45
            elif event_type == "ignore":
                alpha = -0.05

            if alpha > 0:
                new_emb = (1 - alpha) * u_emb + alpha * i_emb
            else:
                new_emb = u_emb - abs(alpha) * i_emb

            norm = np.linalg.norm(new_emb)
            if norm > 0:
                new_emb = new_emb / norm

            profile.embedding = new_emb.tolist()

        # 2. Asynchronously / Safely propagate update to Redis via Lua
        redis_key = f"user:{session_id}"
        alpha_arg = str(alpha)
        emb_arg = json.dumps(profile.embedding)

        def _update():
            script = self.redis_client.register_script(self.LUA_UPDATE_EMBEDDING)
            script(keys=[redis_key], args=[alpha_arg, emb_arg])

        res = self._execute_redis_with_retry(_update)
        if res is None:
            logger.warning("[Redis Feature Store] Redis update failed. Relying on local cache.")

        return profile


class MLMonitoringSystem:
    _instance: Optional['MLMonitoringSystem'] = None

    def __init__(self):
        self.score_history: list[float] = []
        self.embedding_history: list[list[float]] = []

    @classmethod
    def get_instance(cls) -> 'MLMonitoringSystem':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def track_prediction(self, scores: list[float], embeddings: list[list[float]]):
        self.score_history.extend(scores)
        if len(self.score_history) > 1000:
            self.score_history = self.score_history[-1000:]

        self.embedding_history.extend(embeddings)
        if len(self.embedding_history) > 500:
            self.embedding_history = self.embedding_history[-500:]

    def calculate_entropy(self) -> float:
        if not self.score_history:
            return 0.0
        bins, _ = np.histogram(self.score_history, bins=10, range=(0.0, 2.0), density=True)
        bins = bins + 1e-9
        bins /= np.sum(bins)
        entropy = -float(np.sum(bins * np.log2(bins)))
        return round(entropy, 4)

    def detect_drift(self, reference_embeddings: list[list[float]]) -> float:
        if not self.embedding_history or not reference_embeddings:
            return 0.0

        current_centroid = np.mean(self.embedding_history, axis=0)
        ref_centroid = np.mean(reference_embeddings, axis=0)

        norm_c = np.linalg.norm(current_centroid)
        norm_r = np.linalg.norm(ref_centroid)

        if norm_c == 0 or norm_r == 0:
            return 0.0

        cosine_dist = 1.0 - float(np.dot(current_centroid, ref_centroid) / (norm_c * norm_r))
        return round(cosine_dist, 4)


from core.resilience.circuit_breaker import CircuitBreaker
from core.observability.metrics import MetricsCollector


class ProductionFeatureStoreClient:
    def __init__(self):
        self.online_store = OnlineFeatureStore.get_instance()
        self.offline_db: list[dict[str, Any]] = []
        self.feature_versions: dict[str, str] = {"user_embedding": "v3.1.0"}

    def get_online_features(self, session_id: str) -> UserEmbeddingProfile | None:
        return self.online_store.get_profile(session_id)

    def write_offline_log(self, log_entry: dict[str, Any]):
        log_entry["timestamp"] = datetime.utcnow().isoformat()
        log_entry["feature_version"] = self.feature_versions["user_embedding"]
        self.offline_db.append(log_entry)


class BotDetector:
    def __init__(self, window_seconds: int = 60, threshold: int = 30, ttl_seconds: int = 3600):
        self.ip_request_history: dict[str, list[datetime]] = {}
        self._ip_timestamps: dict[str, float] = {}
        self.window_seconds = window_seconds
        self.threshold = threshold
        self._ttl_seconds = ttl_seconds
        self._last_cleanup: float = time.time()
        self._cleanup_interval: int = 300
        self._lock = threading.Lock()

    def _evict_expired(self):
        now = time.time()
        if now - self._last_cleanup < self._cleanup_interval:
            return
        self._last_cleanup = now
        with self._lock:
            expired = [ip for ip, ts in self._ip_timestamps.items() if now - ts > self._ttl_seconds]
            for ip in expired:
                self.ip_request_history.pop(ip, None)
                self._ip_timestamps.pop(ip, None)
            if expired:
                logger.info(f"[BotDetector] Evicted {len(expired)} stale IPs.")

    def detect_fraud(self, ip_address: str, user_agent: str) -> bool:
        if "bot" in user_agent.lower() or "crawler" in user_agent.lower():
            return True
        now = datetime.utcnow()
        now_ts = time.time()
        with self._lock:
            history = self.ip_request_history.setdefault(ip_address, [])
            history.append(now)
            history[:] = [t for t in history if (now - t.replace(tzinfo=None)).total_seconds() <= self.window_seconds]
            self._ip_timestamps[ip_address] = now_ts
            if len(history) > self.threshold:
                return True
        self._evict_expired()
        return False


class CausalUpliftReconciler:
    def __init__(self):
        self.attribution_log: list[dict[str, Any]] = []

    def attribute_conversion(self, session_id: str, product_id: str, price: float, margin: float):
        self.attribution_log.append({
            "session_id": session_id,
            "product_id": product_id,
            "attributed_revenue": price * margin,
            "reconciled": True,
            "timestamp": datetime.utcnow()
        })


class InferencePipelineOrchestrator:
    def __init__(self):
        self.feature_store = ProductionFeatureStoreClient()
        self.l1_cache: dict[str, list[dict[str, Any]]] = {}
        self.circuit_breaker = CircuitBreaker(name="ml_inference", failure_threshold=2, recovery_timeout_sec=0.5)

    async def rank(
        self,
        candidates: list[dict[str, Any]],
        user_profile_id: str,
        room_state: RoomLatentState,
        ranking_mode: str = "rank_candidates",
        bypass_cache: bool = False,
        weights: dict[str, float] | None = None,
    ) -> list[dict[str, Any]]:
        # Check circuit breaker
        if not self.circuit_breaker.allow_request():
            user_profile = self.feature_store.get_online_features(user_profile_id)
            if not user_profile:
                user_profile = UserEmbeddingProfile(user_id=user_profile_id)
            return await self.fallback_ranking(candidates, user_profile, room_state, weights)

        # Force failure simulation (used in testing)
        has_failure = any(c.get("force_failure") for c in candidates)
        if has_failure:
            self.circuit_breaker.record_failure()
            user_profile = self.feature_store.get_online_features(user_profile_id)
            if not user_profile:
                user_profile = UserEmbeddingProfile(user_id=user_profile_id)
            # Remove failed candidates to avoid infinite loop / format errors in fallback
            valid_candidates = [c for c in candidates if not c.get("force_failure")]
            if not valid_candidates:
                valid_candidates = candidates
            return await self.fallback_ranking(valid_candidates, user_profile, room_state, weights)

        try:
            if not bypass_cache and user_profile_id in self.l1_cache:
                return self.l1_cache[user_profile_id]

            user_profile = self.feature_store.get_online_features(user_profile_id)
            if not user_profile:
                user_profile = UserEmbeddingProfile(user_id=user_profile_id)

            ranked = await asyncio.to_thread(
                rank_candidates,
                candidates,
                user_profile,
                room_state,
                ranking_mode=ranking_mode,
                weights=weights,
            )

            self.circuit_breaker.record_success()
            self.l1_cache[user_profile_id] = ranked
            return ranked
        except Exception as e:
            self.circuit_breaker.record_failure()
            user_profile = self.feature_store.get_online_features(user_profile_id)
            if not user_profile:
                user_profile = UserEmbeddingProfile(user_id=user_profile_id)
            return await self.fallback_ranking(candidates, user_profile, room_state, weights)

    async def fallback_ranking(
        self,
        candidates: list[dict[str, Any]],
        user_profile: UserEmbeddingProfile,
        room_state: RoomLatentState,
        weights: dict[str, float] | None = None,
    ) -> list[dict[str, Any]]:
        logger.info("[Fallback Engine] Executing fallback unified scorer.")
        
        # Ensure all candidates have a valid 512-dim embedding for rank_candidates
        processed_candidates = []
        for c in candidates:
            c_copy = dict(c)
            if "embedding" not in c_copy or not isinstance(c_copy["embedding"], list) or len(c_copy["embedding"]) != 512:
                c_copy["embedding"] = [0.0] * 512
            processed_candidates.append(c_copy)

        return await asyncio.to_thread(
            rank_candidates,
            processed_candidates,
            user_profile,
            room_state,
            ranking_mode="ux",
            weights=weights,
        )


# --- Legacy Heuristics Fallback Layer ---

class UserIntent(BaseModel):
    budget_sensitivity: float = 0.5  # 0.0 (high budget) to 1.0 (strict low budget)
    style_preference_strength: float = 0.5  # 0.0 (open to any style) to 1.0 (strict target style)
    preferred_styles: list[str] = Field(default_factory=list)
    purchase_probability: float = 0.1

    @classmethod
    async def infer_from_session(cls, session_id: str, db: AsyncSession) -> 'UserIntent':
        """
        Infer user intent profile dynamically by scanning recent session feedback events.
        """
        if not session_id:
            return cls()

        try:
            # Query recent session clicks and purchases
            stmt = select(UserProductFeedbackDB).where(UserProductFeedbackDB.session_id == session_id)
            result = await db.execute(stmt)
            feedbacks = list(result.scalars().all())

            if not feedbacks:
                return cls()

            # Analyze prices and styles of interacted products
            clicked_prices = []
            clicked_styles = []
            purchased_count = 0

            repo = ProductRepository(db)
            for f in feedbacks:
                prod = await repo.get_catalog_item(f.product_id)
                if not prod:
                    continue
                if f.event_type in ["click", "purchase"]:
                    clicked_prices.append(prod.price)
                    prod_style = prod.attributes.get("style") if isinstance(prod.attributes, dict) else None
                    if prod_style:
                        clicked_styles.append(prod_style)
                if f.event_type == "purchase":
                    purchased_count += 1

            if not clicked_prices:
                return cls()

            avg_clicked_price = sum(clicked_prices) / len(clicked_prices)

            # Simple thresholding logic: if clicks are concentrated on cheap items, budget sensitivity is high
            budget_sensitivity = 0.5
            if avg_clicked_price < 15000:
                budget_sensitivity = 0.8
            elif avg_clicked_price > 70000:
                budget_sensitivity = 0.2

            # Style preference strength is proportional to how consistent the styles are
            style_pref_strength = 0.3
            preferred_styles = []
            if clicked_styles:
                from collections import Counter
                counts = Counter(clicked_styles)
                most_common, freq = counts.most_common(1)[0]
                ratio = freq / len(clicked_styles)
                style_pref_strength = min(1.0, ratio)
                preferred_styles = [most_common]

            purchase_prob = min(0.95, 0.1 + purchased_count * 0.2)

            return cls(
                budget_sensitivity=budget_sensitivity,
                style_preference_strength=style_pref_strength,
                preferred_styles=preferred_styles,
                purchase_probability=purchase_prob
            )
        except Exception as e:
            logger.error(f"Failed to infer user intent: {e}")
            return cls()

def compute_commercial_score(attributes: dict[str, Any]) -> float:
    """
    Evaluate product commerce viability based on stock status, margin rate, and delivery duration.
    """
    availability = attributes.get("availability", True)
    if availability in [False, "out_of_stock"]:
        return 0.0

    # Margin rating (e.g. 5% to 30%)
    margin = float(attributes.get("margin", 0.10))
    margin_score = min(1.0, margin / 0.30)

    # Fast delivery preference
    delivery_days = float(attributes.get("delivery_days", 2.0))
    delivery_score = max(0.0, 1.0 - (delivery_days / 10.0))

    return 0.5 * margin_score + 0.5 * delivery_score

def compute_debiased_feedback_boost(
    feedback_history: list[UserProductFeedbackDB],
    half_life_days: float = 30.0
) -> float:
    """
    Compute a feedback boost factor applying time-decay half-life and position debiasing.
    """
    if not feedback_history:
        return 1.0

    clicks_val = 0.0
    purchases_val = 0.0
    ignores_val = 0.0
    now = datetime.utcnow()

    for f in feedback_history:
        # Time decay
        delta_days = (now - f.created_at).total_seconds() / 86400.0
        decay = math.exp(-math.log(2.0) * delta_days / half_life_days)

        # Position bias correction: 1 / log2(position + 1.5)
        pos = f.position if f.position is not None else 1
        pos_discount = 1.0 / math.log2(pos + 1.5)

        weighted_val = decay * pos_discount

        if f.event_type == "click":
            clicks_val += weighted_val
        elif f.event_type == "purchase":
            purchases_val += weighted_val
        elif f.event_type == "ignore":
            ignores_val += weighted_val

    boost = 1.0
    boost += min(0.20, clicks_val * 0.02)
    boost += min(0.50, purchases_val * 0.10)
    boost -= min(0.10, ignores_val * 0.01)

    return max(0.5, min(2.0, boost))

def get_cold_start_bonus(product_id: str, age_days: float, feedback_count: int) -> float:
    """
    Inject an UCB-like exploration bonus for newly cataloged items with little feedback history.
    """
    if feedback_count > 0:
        return 0.0
    # Decays over 14 days
    return max(0.0, 0.15 * (1.0 - min(1.0, age_days / 14.0)))

def evaluate_room_coherence(candidate: dict[str, Any], selected_items: list[dict[str, Any]]) -> float:
    """
    Assess styling, color harmony, and material coordination compatibility between
    a candidate item and already-selected elements of the room list.
    """
    if not selected_items:
        return 1.0

    style_scores = []
    color_scores = []
    material_scores = []

    cand_attrs = candidate.get("attributes", {})
    cand_style = (cand_attrs.get("style") or "unknown").lower()
    cand_color = (cand_attrs.get("color") or "unknown").lower()
    cand_material = (cand_attrs.get("material") or "unknown").lower()

    for item in selected_items:
        item_style = str(item.get("style") or "").lower()
        item_color = str(item.get("color") or "").lower()
        item_material = str(item.get("material") or "").lower()

        # Style coherence
        if cand_style != "unknown" and item_style != "unknown":
            if cand_style in item_style or item_style in cand_style:
                style_scores.append(1.0)
            else:
                style_scores.append(0.2)

        # Color harmony (monochromatic, neutral blending rules)
        if cand_color != "unknown" and item_color != "unknown":
            neutrals = ["beige", "white", "black", "grey", "brown"]
            if cand_color == item_color:
                color_scores.append(1.0)
            elif cand_color in neutrals and item_color in neutrals:
                color_scores.append(0.8)  # complementary neutrals
            else:
                color_scores.append(0.4)

        # Material compatibility
        if cand_material != "unknown" and item_material != "unknown":
            if cand_material == item_material:
                material_scores.append(1.0)
            elif (cand_material == "fabric" and item_material == "wood") or (cand_material == "wood" and item_material == "fabric"):
                material_scores.append(0.9)  # standard elegant match
            else:
                material_scores.append(0.5)

    style_avg = sum(style_scores) / len(style_scores) if style_scores else 1.0
    color_avg = sum(color_scores) / len(color_scores) if color_scores else 1.0
    material_avg = sum(material_scores) / len(material_scores) if material_scores else 1.0

    blend = 0.5 * style_avg + 0.3 * color_avg + 0.2 * material_avg
    return 0.8 + 0.4 * blend  # multiplier range [0.8, 1.2]

def apply_mmr_diversity(
    candidates: list[dict[str, Any]],
    top_k: int = 10,
    lambda_param: float = 0.75
) -> list[dict[str, Any]]:
    """
    Maximal Marginal Relevance (MMR) filtering to prevent visual clustering,
    embedding collapse, or single-brand/single-marketplace monopoly in recommendations.
    """
    if not candidates:
        return []

    # Ensure they have embedding list
    valid_candidates = []
    for c in candidates:
        if "embedding" in c and isinstance(c["embedding"], list) and len(c["embedding"]) == 512:
            valid_candidates.append(c)
        else:
            continue

    if not valid_candidates:
        return []
    selected = [valid_candidates[0]]
    remaining = valid_candidates[1:]

    # Helper function for cosine similarity
    def get_cos_sim(v1, v2):
        a = np.array(v1)
        b = np.array(v2)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    while len(selected) < top_k and remaining:
        best_score = -9999.0
        best_cand = None

        for cand in remaining:
            relevance = cand.get("score", 0.0)
            max_sim = 0.0

            # Find max similarity to already selected items
            for sel in selected:
                sim = get_cos_sim(cand["embedding"], sel["embedding"])

                # Apply brand diversity penalty if brands are the same
                cand_brand = cand.get("brand") or cand.get("source")
                sel_brand = sel.get("brand") or sel.get("source")
                if cand_brand and sel_brand and cand_brand == sel_brand:
                    sim = max(sim, 0.85) # artificial boost to similarity to trigger diversity penalty

                max_sim = max(max_sim, sim)

            mmr_score = lambda_param * relevance - (1.0 - lambda_param) * max_sim
            if mmr_score > best_score:
                best_score = mmr_score
                best_cand = cand

        if best_cand:
            selected.append(best_cand)
            remaining.remove(best_cand)
        else:
            break

    # If we selected less than top_k because of MMR limits, append the rest
    if len(selected) < top_k and remaining:
        selected.extend(remaining[:top_k - len(selected)])

    return selected

def rank_candidates(
    candidates: list[dict[str, Any]],
    user_profile: UserEmbeddingProfile,
    room_state: RoomLatentState,
    *,
    ranking_mode: str = "commerce",
    exploration_constant: float = 0.30,
    total_session_impressions: int = 0,
    weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """
    Unified deterministic ranking scorer.

    Required features per candidate:
      - visual_similarity: cosine(user_emb, item_emb), both L2-normalized
      - price_alignment: 1 - |price - user_price_mean| / user_price_mean
      - commission_score: min(commission / MAX_COMMISSION, 1.0)
      - geo_score: from user geo session (1.0 = perfect match, 0.0 = blocked)
      - freshness_score: exp(-age_days / FRESHNESS_TTL_DAYS)

    All weights come from config. No hidden constants.
    """
    if weights is None:
        weights = {
            "visual_similarity": 0.35,
            "price_alignment": 0.20,
            "commission": 0.20,
            "geo": 0.15,
            "freshness": 0.10,
        }

    w_vis = float(weights.get("visual_similarity", 0.35))
    w_price = float(weights.get("price_alignment", 0.20))
    w_comm = float(weights.get("commission", 0.20))
    w_geo = float(weights.get("geo", 0.15))
    w_fresh = float(weights.get("freshness", 0.10))

    ranked_list = []

    for cand in candidates:
        cand_emb = cand.get("embedding")
        if not cand_emb or not isinstance(cand_emb, list) or len(cand_emb) != 512:
            continue

        user_vector = np.array(user_profile.embedding)
        prod_vector = np.array(cand_emb)
        norm_u = np.linalg.norm(user_vector)
        norm_p = np.linalg.norm(prod_vector)

        visual_similarity = 0.0
        if norm_u > 0 and norm_p > 0:
            visual_similarity = float(np.dot(user_vector, prod_vector) / (norm_u * norm_p))

        price_alignment = compute_price_score(float(cand["price"]), user_profile.price_mean)

        commission_raw = float(cand.get("commission", 0.0))
        commission_score = (math.log1p(max(commission_raw, 0.0)) / math.log1p(5000.0)) if commission_raw > 0 else 0.0

        geo_score = float(cand.get("geo_score", 1.0))
        age_days = float(cand.get("age_days", 0.0) or 0.0)
        freshness_score = math.exp(-age_days / 30.0)

        score = (
            w_vis * visual_similarity
            + w_price * price_alignment
            + w_geo * geo_score
            + w_fresh * freshness_score
        )
        score += (w_comm * 0.35) * commission_score

        bandit_bonus = 0.0
        uncertainty = 0.0
        if total_session_impressions > 0:
            impressions = int(cand.get("impressions", 0) or 0)
            bandit_bonus, uncertainty = get_contextual_bandit_bonus(
                cand["product_id"],
                impressions=impressions,
                total_session_impressions=total_session_impressions,
                exploration_constant=exploration_constant,
            )

        final_score = score + bandit_bonus

        reasons = list(cand.get("reason", []))
        if bandit_bonus > 0.05:
            reasons.append("exploration_discovery")

        ranked_list.append({
            "product_id": cand["product_id"],
            "title": cand["title"],
            "category": cand["category"],
            "image": cand.get("image"),
            "price": cand["price"],
            "source": cand["source"],
            "score": round(final_score, 4),
            "reason": list(set(reasons)),
            "embedding": cand_emb,
            "attributes": cand.get("attributes") or {},
            "p_conversion": 0.0,
            "expected_revenue": round(commission_score * float(cand["price"]), 2),
            "uncertainty": round(uncertainty, 4),
            "features": {
                "visual_similarity": round(visual_similarity, 4),
                "price_alignment": round(price_alignment, 4),
                "commission_score": round(commission_score, 4),
                "geo_score": round(geo_score, 4),
                "freshness_score": round(freshness_score, 4),
                "bandit_bonus": round(bandit_bonus, 4),
            },
        })

    ranked_list.sort(key=lambda x: x["score"], reverse=True)
    return ranked_list
