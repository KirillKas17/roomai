from typing import Any, Dict, List, Optional
from core.logging.logger import get_logger

logger = get_logger()

def infer_style(
    scene_object: Dict[str, Any],
    matches: List[Dict[str, Any]],
    default_styles: Optional[List[str]] = None
) -> Dict[str, float]:
    """
    Infer the style of a scene object as a distribution across styles,
    derived from the object's style hint and the styles of its top matched products.
    """
    styles = default_styles or ["modern", "scandinavian", "minimalist", "classic", "industrial"]
    distribution = {style: 0.0 for style in styles}
    
    # 1. Base weights from scene object style hint
    obj_hint = scene_object.get("style_hint")
    if obj_hint:
        obj_hint = obj_hint.lower()
        # Find matches or fuzzy matches in our style list
        hint_found = False
        for s in styles:
            if s in obj_hint or obj_hint in s:
                distribution[s] += 0.5
                hint_found = True
        if not hint_found:
            # Add dynamic style if not in defaults
            distribution[obj_hint] = 0.5
            styles.append(obj_hint)

    # 2. Add weights from matching products, scaled by their scores
    total_match_weight = 0.0
    for match in matches[:5]:  # consider top 5 matches
        score = match.get("score", 0.0)
        prod_style = match.get("attributes", {}).get("style") if isinstance(match.get("attributes"), dict) else None
        
        # If product style is not directly in attributes, maybe try other ways
        if not prod_style:
            # Try to see if title contains style names
            title_lower = match.get("title", "").lower()
            for s in styles:
                if s in title_lower:
                    distribution[s] += score * 0.2
                    total_match_weight += score * 0.2
        else:
            # Handle prod_style being a string or list
            prod_styles = [prod_style] if isinstance(prod_style, str) else (prod_style if isinstance(prod_style, list) else [])
            for ps in prod_styles:
                if not isinstance(ps, str):
                    continue
                ps_lower = ps.lower()
                style_found = False
                for s in styles:
                    if s in ps_lower or ps_lower in s:
                        distribution[s] += score * 0.3
                        total_match_weight += score * 0.3
                        style_found = True
                if not style_found:
                    distribution[ps_lower] = score * 0.3
                    total_match_weight += score * 0.3
                    styles.append(ps_lower)

    # 3. Ensure we have at least some distribution (avoid division by zero or completely empty)
    total = sum(distribution.values())
    if total == 0.0:
        # Equal distribution across defaults
        for s in default_styles or ["modern", "scandinavian", "minimalist"]:
            distribution[s] = 1.0
        total = sum(distribution.values())

    # 4. Normalize
    normalized = {}
    for style, weight in distribution.items():
        val = weight / total
        if val > 0.01:  # filter out extremely small values
            normalized[style] = round(val, 2)

    # Re-normalize after filtering minor styles
    new_total = sum(normalized.values())
    if new_total > 0:
        normalized = {k: round(v / new_total, 2) for k, v in normalized.items()}

    # Sort descending
    return dict(sorted(normalized.items(), key=lambda item: item[1], reverse=True))
