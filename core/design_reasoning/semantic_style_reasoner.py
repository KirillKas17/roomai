import json
from typing import Any, Optional
from pydantic import BaseModel, Field

from core.logging.logger import get_logger
from core.config.loader import get_config

logger = get_logger()

# Дизайн-пакеты для стилей (используются как дефолты или в mock_mode)
STYLE_PRESETS_DATA = {
    "scandinavian": {
        "name": "Scandinavian",
        "description": "Bright, functional, light wood and hygge textiles.",
        "style_pos": "Scandinavian style, clean lines, cozy hygge atmosphere",
        "colors": ["light muted tones", "soft white", "grey", "pale blue", "warm wood accents"],
        "materials": ["light oak", "pine wood", "natural linen", "wool knits"],
        "forbidden_materials": ["dark mahogany", "neon plastics", "shiny chrome", "cyberpunk colors"],
        "lighting": "bright natural daylight, soft diffused sun rays",
        "rules": [
            "Keep layout open and airy",
            "Use cozy functional furniture",
            "Focus on clean minimalist lines"
        ],
        "decor_hints": "minimalist functional furniture, cozy rugs, green house plants",
        "composition_hints": "clean lines, open airy space, clutter-free layout, hygge atmosphere",
        "texture_hints": "soft textiles, matte finishes, raw natural wood grains",
        "furniture_vocabulary": {
            "sofa": "minimalist functional wooden sofa, cozy light grey fabric",
            "couch": "minimalist functional wooden sofa, cozy light grey fabric",
            "chair": "Nordic designer accent chair, light wood legs",
            "table": "light birch coffee table, clean design",
            "dining table": "clean light wood dining table",
            "bed": "simple wooden bed frame, light linen sheets",
            "cabinet": "clean light wood sideboard, minimalist hardware"
        },
        "decoration_vocabulary": {
            "rug": "cozy thick woven wool rug",
            "plant": "green house plants, minimalist ceramic pots",
            "lamp": "simple modern paper shade floor lamp",
            "art": "minimalist line art in light wood frames",
            "pillow": "soft knitted throw pillows"
        }
    },
    "japandi": {
        "name": "Japandi",
        "description": "Hybrid of Japanese minimalism and Scandinavian warmth.",
        "style_pos": "Japandi style, Japanese minimalism meets Scandinavian functionality, Zen atmosphere",
        "colors": ["warm oak", "soft beige", "cream", "sand", "charcoal accents", "warm neutrals"],
        "materials": ["light oak", "bamboo", "paper shoji texture", "linen", "matte ceramics"],
        "forbidden_materials": ["chrome", "blue glossy marble", "neon plastics", "loft concrete"],
        "lighting": "natural daylight, soft shadows, warm ambient lighting",
        "rules": [
            "Keep furniture low to the ground",
            "Maintain empty space (Ma concept)",
            "Use organic, asymmetrical shapes"
        ],
        "decor_hints": "low-profile sleek furniture, simple organic forms, bonsai or single branch in vase, zen decor",
        "composition_hints": "japanese minimalism meets scandinavian functionality, clean geometry, wabi-sabi elegance",
        "texture_hints": "rough textured ceramics, smooth wood, woven tatami textures",
        "furniture_vocabulary": {
            "sofa": "low-profile minimalist sofa, off-white boucle upholstery",
            "couch": "low-profile minimalist sofa, off-white boucle upholstery",
            "chair": "low-slung walnut accent chair with woven cane back",
            "table": "solid warm oak coffee table, organic wabi-sabi shape",
            "dining table": "honed travertine dining table, elegant modern base",
            "bed": "low-profile platform bed, raw oak frame, simple beige linens",
            "cabinet": "sleek oak sideboard with sliding slatted wooden doors"
        },
        "decoration_vocabulary": {
            "rug": "textured jute rug, natural fiber",
            "plant": "single zen bonsai tree or delicate branch in ceramic vase",
            "lamp": "washi paper pendant lamp, warm ambient glow",
            "art": "organic abstract plaster relief art, earthy tones",
            "decor": "handmade matte stoneware ceramics, simple wabi-sabi vessels"
        }
    },
    "minimal": {
        "name": "Minimalist",
        "description": "Monochromatic, decluttered space, clean geometry and stark lines.",
        "style_pos": "minimalist interior, simple forms, decluttered space, calm atmosphere",
        "colors": ["monochromatic", "stark white", "deep black", "cold grey", "neutral undertones"],
        "materials": ["polished concrete", "brushed steel", "glass", "smooth lacquered surfaces"],
        "forbidden_materials": ["maximalist clutter", "ornate moldings", "plush velvet", "colorful patterns"],
        "lighting": "stark clean light, graphic shadows, architectural light sources",
        "rules": [
            "Hide all clutter and wires",
            "Focus on perfect symmetry",
            "Ensure strong lines and extreme simplicity"
        ],
        "decor_hints": "decluttered space, hidden storage, ultra-simple geometric furniture, no unnecessary ornaments",
        "composition_hints": "perfect symmetry, strong lines, extreme simplicity, spaciousness",
        "texture_hints": "ultra-smooth matte surfaces, seamless joints, glossy glass reflections",
        "furniture_vocabulary": {
            "sofa": "sleek blocky modular sofa, charcoal grey matte fabric",
            "couch": "sleek blocky modular sofa, charcoal grey matte fabric",
            "chair": "stark geometric accent chair, black matte metal frame",
            "table": "seamless polished concrete block coffee table",
            "dining table": "minimal black metal and glass dining table",
            "bed": "integrated floating bed platform, monochrome sheets",
            "cabinet": "handleless push-to-open seamless white matte cabinets"
        },
        "decoration_vocabulary": {
            "rug": "ultra-thin flat-weave monochrome rug",
            "plant": "single large architectural snake plant",
            "lamp": "recessed architectural linear light profile, minimal glare",
            "art": "large scale monochrome abstract canvas, frameless",
            "decor": "extreme clutter-free space, completely bare surfaces"
        }
    },
    "luxury": {
        "name": "Luxury",
        "description": "High-end premium materials, dramatic accent lighting, gold and brass accents.",
        "style_pos": "luxury interior, premium materials, elegant decor, expensive look, marble and gold accents",
        "colors": ["deep rich tones", "emerald green", "royal blue", "marble white", "gold and brass accents"],
        "materials": ["calacatta marble", "polished brass", "velvet upholstery", "dark walnut wood", "silk"],
        "forbidden_materials": ["raw concrete", "rough pine", "cheap plastics", "distressed leather"],
        "lighting": "warm golden glow, dramatic accent lighting, sparkling reflection highlights",
        "rules": [
            "Use symmetrical elegant layouts",
            "Focus on statement lighting",
            "Ensure rich layered materials"
        ],
        "decor_hints": "statement chandelier, ornate gold frames, high-end design furniture, plush rugs",
        "composition_hints": "elegant symmetry, grandiose proportions, rich layered composition",
        "texture_hints": "soft velvet, glossy polished stone, reflective metallic sheen",
        "furniture_vocabulary": {
            "sofa": "plush curved designer sofa, rich emerald velvet upholstery",
            "couch": "plush curved designer sofa, rich emerald velvet upholstery",
            "chair": "elegant accent chair, polished brass base, velvet upholstery",
            "table": "premium Calacatta marble coffee table, gold brass details",
            "dining table": "polished marble dining table, gold brass inlay",
            "bed": "grandiose bed, tall tufted velvet headboard, silk sheets",
            "cabinet": "dark polished walnut credenza, inlaid brass details"
        },
        "decoration_vocabulary": {
            "rug": "thick high-pile silk rug, soft sheen",
            "plant": "luxurious white orchids in polished metallic bowl",
            "lamp": "grand crystal chandelier or modern cascading brass pendant",
            "art": "oil painting in ornate gold leaf frame",
            "decor": "decorative crystal vases, polished brass accessories"
        }
    },
    "loft": {
        "name": "Loft",
        "description": "Industrial warehouse base softened with raw textures and warm Edison lights.",
        "style_pos": "loft style, industrial design, exposed brick, metal accents, open space, urban feeling",
        "colors": ["terracotta brick red", "iron black", "concrete grey", "weathered brown leather"],
        "materials": ["exposed brick", "raw concrete", "structural steel", "reclaimed wood", "distressed leather"],
        "forbidden_materials": ["glossy gold", "shiny chrome", "plush velvet", "ornate details"],
        "lighting": "moody industrial lighting, warm Edison bulbs, large factory window daylight",
        "rules": [
            "Expose structural brick/concrete",
            "Soften metal surfaces with leather/wood",
            "Maintain high open ceilings"
        ],
        "decor_hints": "industrial pendant lights, large metallic pipes, vintage leather sofa, metal wire racks",
        "composition_hints": "open loft floor plan, high ceilings, raw architectural elements, urban aesthetic",
        "texture_hints": "rough brick walls, cold concrete, matte metal, textured leather grains",
        "furniture_vocabulary": {
            "sofa": "deep chesterfield sofa, weathered brown leather",
            "couch": "deep chesterfield sofa, weathered brown leather",
            "chair": "vintage industrial iron-framed accent chair",
            "table": "heavy reclaimed wood coffee table, black steel legs",
            "dining table": "raw wood and metal pipe dining table",
            "bed": "industrial black iron pipe bed frame, dark grey linens",
            "cabinet": "distressed wood and iron wire mesh storage cabinet"
        },
        "decoration_vocabulary": {
            "rug": "distressed vintage pattern rug, faded colors",
            "plant": "large leafy fiddle-leaf fig in weathered concrete pot",
            "lamp": "adjustable matte black metal track lights, warm Edison bulbs",
            "art": "large scale street art or technical blueprints on metal sheets",
            "decor": "exposed copper pipes, gears, industrial metal wall clock"
        }
    },
    "warm_modern": {
        "name": "Warm Modern",
        "description": "Modern sleek lines mixed with warm wood and cozy earth-toned textures.",
        "style_pos": "warm modern style, clean lines, cozy earth-toned textures",
        "colors": ["warm taupe", "terracotta", "olive green", "cream", "mustard yellow", "rich brown"],
        "materials": ["teak wood", "travertine stone", "bouclé fabrics", "matte brass", "leather"],
        "forbidden_materials": ["neon colors", "rough untreated wood", "chrome", "stark white minimalism"],
        "lighting": "warm golden hour sun, cozy low-level lamps",
        "rules": [
            "Mix curved seating with geometric cabinets",
            "Use rich layered textiles",
            "Establish a clear focal art wall"
        ],
        "decor_hints": "mid-century modern furniture, abstract art, ceramic sculptures, cozy earth-toned throw blankets",
        "composition_hints": "inviting cozy layout, clean modern lines, balanced organic shapes",
        "texture_hints": "nubby bouclé, porous travertine stone, warm smooth leather, oiled wood finish",
        "furniture_vocabulary": {
            "sofa": "curved contemporary modular sofa, beige boucle upholstery",
            "couch": "curved contemporary modular sofa, beige boucle upholstery",
            "chair": "mid-century modern teak lounge chair, camel leather",
            "table": "organic travertine stone coffee table, soft rounded edges",
            "dining table": "mid-century modern teak dining table",
            "bed": "warm walnut wood bed frame, layered neutral linen bedding",
            "cabinet": "floating teak sideboard, clean mid-century lines"
        },
        "decoration_vocabulary": {
            "rug": "chunky knit wool rug, cream color",
            "plant": "leafy monstera plant in textured clay planter",
            "lamp": "sculptural brass floor lamp, warm indirect lighting",
            "art": "warm earth-toned abstract expressionist painting",
            "decor": "textured matte ceramic sculptures, warm wood trays"
        }
    },
    "dark_modern": {
        "name": "Dark Modern",
        "description": "Sleek masculine elegance with integrated LED strip profiles and dark oak wood.",
        "style_pos": "dark modern style, sleek dark lines, masculine elegance",
        "colors": ["deep charcoal", "matte obsidian", "dark oak", "brushed gunmetal", "bronze accents"],
        "materials": ["dark stained oak", "black slate", "tinted glass", "premium dark leather", "matte metal"],
        "forbidden_materials": ["bright neon", "shabby chic pastel colors", "ornate gold"],
        "lighting": "moody indirect low-light, ambient soft glowing LEDs, accent spot lighting",
        "rules": [
            "Use seamless dark surfaces",
            "Integrate linear LED profiles",
            "Emphasize moody spot lighting"
        ],
        "decor_hints": "integrated LED strip profiles, minimalist dark sculptures, structural furniture, abstract monochrome art",
        "composition_hints": "mysterious masculine elegance, sleek hidden elements, seamless dark lines",
        "texture_hints": "brushed metal, tactile matte slate, dark open-grain wood, soft velvet",
        "furniture_vocabulary": {
            "sofa": "low-profile modular sofa, deep charcoal grey leather",
            "couch": "low-profile modular sofa, deep charcoal grey leather",
            "chair": "modern lounge chair in black matte metal and dark fabric",
            "table": "brushed gunmetal coffee table or black slate block",
            "dining table": "dark tinted glass dining table, black metal base",
            "bed": "dark stained oak platform bed, charcoal grey silk sheets",
            "cabinet": "matte black open-grain oak side cabinet"
        },
        "decoration_vocabulary": {
            "rug": "dark charcoal textured wool rug",
            "plant": "minimalist dark green plant in black obsidian planter",
            "lamp": "integrated linear LED strip profiles, moody indirect spotlight",
            "art": "moody black-and-white architectural photography in black frames",
            "decor": "dark tinted glass vases, brushed bronze bowls"
        }
    },
    "cozy_natural": {
        "name": "Cozy Natural",
        "description": "Earthy biophilic design with woven rattan and abundant green house plants.",
        "style_pos": "cozy natural style, biophilic design, earthy relaxing atmosphere",
        "colors": ["sage green", "cream", "oatmeal", "warm sand", "soft terracotta", "natural wood tones"],
        "materials": ["woven rattan", "raw light ash wood", "organic linen", "cotton", "terracotta clay"],
        "forbidden_materials": ["polished chrome", "glossy surfaces", "stark neon plastics"],
        "lighting": "bright natural daylight, warm sunbeams filtering through leaves",
        "rules": [
            "Integrate biophilic plants",
            "Use warm soft textures",
            "Keep natural wood finishes raw"
        ],
        "decor_hints": "abundant indoor green plants, hand-woven baskets, thick knit throw blankets, ceramic vases",
        "composition_hints": "earthy relaxing atmosphere, botanical elements, biophilic harmonious design",
        "texture_hints": "chunky knits, rough woven rattan, porous clay, soft organic linen crinkles",
        "furniture_vocabulary": {
            "sofa": "relaxed loose-cover linen sofa, oatmeal color",
            "couch": "relaxed loose-cover linen sofa, oatmeal color",
            "chair": "woven rattan lounge chair with soft cotton cushion",
            "table": "raw ash wood coffee table, rustic tree slice shape",
            "dining table": "solid ash dining table with raw finish",
            "bed": "raw ash wood bed frame, organic crinkled linen sheets",
            "cabinet": "woven rattan front credenza, light ash wood frame"
        },
        "decoration_vocabulary": {
            "rug": "natural braided seagrass or jute rug",
            "plant": "cascading hanging ivy, lush ferns, potted plants everywhere",
            "lamp": "woven bamboo or rattan basket pendant light",
            "art": "botanical leaf prints or woven macrame wall hanging",
            "decor": "terracotta clay pots, dried grass in ceramic vases"
        }
    },
    "hotel_style": {
        "name": "Hotel Style",
        "description": "Symmetrical neat layout, premium boutique feel with crisp ironed linens.",
        "style_pos": "hotel style, premium boutique feel, extremely tidy design",
        "colors": ["pristine crisp white", "warm greige", "champagne gold", "soft taupe", "navy accents"],
        "materials": ["high-thread-count cotton linen", "polished chrome", "plush thick carpet", "walnut", "leather panels"],
        "forbidden_materials": ["cluttered objects", "distressed rustic wood", "neon lights"],
        "lighting": "warm luxurious hotel lighting, functional reading spots, soft under-bed nightlights",
        "rules": [
            "Establish bedside symmetry",
            "Focus on premium textures",
            "Create neat and welcoming space"
        ],
        "decor_hints": "symmetrical bedside lamps or wall sconces, large decorative mirrors, elegant flower arrangement, neat stationery",
        "composition_hints": "symmetrical neat layout, premium boutique feel, extremely tidy and welcoming design",
        "texture_hints": "stiff ironed cotton sheets, plush soft carpet underfoot, polished chrome reflection, smooth walnut veneer",
        "furniture_vocabulary": {
            "sofa": "neat tailor-made transitional sofa, classic grey fabric",
            "couch": "neat tailor-made transitional sofa, classic grey fabric",
            "chair": "symmetrical pair of sleek tub chairs, navy blue upholstery",
            "table": "symmetrical dark walnut side tables, glass top coffee table",
            "dining table": "elegant dark walnut dining table, brass trim",
            "bed": "king-size bed, tall upholstered headboard, crisp ironed white linens",
            "cabinet": "symmetrical built-in walnut wardrobe with brass handles"
        },
        "decoration_vocabulary": {
            "rug": "thick wall-to-wall plush carpet or large neat greige rug",
            "plant": "neatly pruned boxwood or white roses in crystal vase",
            "lamp": "symmetrical designer bedside lamps, warm white fabric shades",
            "art": "curated landscape photography prints in identical silver frames",
            "decor": "decorative trays, designer books, neat desk stationery"
        }
    }
}


class SemanticStylePlan(BaseModel):
    style_name: str
    description: str = ""
    target_palette: list[str] = Field(default_factory=list)
    recommended_materials: list[str] = Field(default_factory=list)
    clashing_materials: list[str] = Field(default_factory=list)
    lighting_profile: str = ""
    layout_rules: list[str] = Field(default_factory=list)
    positive_prompts: list[str] = Field(default_factory=list)
    negative_prompts: list[str] = Field(default_factory=list)
    furniture_vocabulary: dict[str, str] = Field(default_factory=dict)
    decoration_vocabulary: dict[str, str] = Field(default_factory=dict)


class SemanticStyleReasoner:
    """
    Decides on style harmonization rules and generates semantic style plans.
    Utilizes LLM parsing or rule-based style templates.
    """

    def __init__(self):
        self.config = get_config()

    def _get_llm(self) -> Optional[Any]:
        from core.providers.registry import ProviderRegistry, ProviderType
        try:
            return ProviderRegistry.get_instance().get(ProviderType.LLM)
        except Exception as e:
            logger.debug(f"LLM Provider not registered: {e}")
            return None

    async def plan_style(self, prompt: str, requested_style: Optional[str] = None, trace_id: Optional[str] = None) -> SemanticStylePlan:
        # Синонимы и отображения для обеспечения полной совместимости
        style_aliases = {
            "scandinavian": "scandinavian",
            "scandi": "scandinavian",
            "сканди": "scandinavian",
            "скандинавский": "scandinavian",
            
            "japandi": "japandi",
            "джапанди": "japandi",
            
            "minimalist": "minimal",
            "minimalism": "minimal",
            "minimal": "minimal",
            "минимализм": "minimal",
            
            "luxury": "luxury",
            "luxury_minimalism": "luxury",
            "люкс": "luxury",
            
            "loft": "loft",
            "soft_industrial": "loft",
            "лофт": "loft",
            
            "warm_modern": "warm_modern",
            "warm_contemporary": "warm_modern",
            "теплый_модерн": "warm_modern",
            
            "dark_modern": "dark_modern",
            "темный_модерн": "dark_modern",
            
            "cozy_natural": "cozy_natural",
            "эко": "cozy_natural",
            
            "hotel_style": "hotel_style",
            "отель": "hotel_style",
        }

        normalized_prompt = prompt.lower()
        matched_style = None

        if requested_style:
            style_norm = requested_style.lower().strip().replace(" ", "_")
            matched_style = style_aliases.get(style_norm, style_norm)

        if not matched_style or matched_style not in STYLE_PRESETS_DATA:
            for alias, resolved in style_aliases.items():
                alias_spaced = alias.replace("_", " ")
                if alias_spaced in normalized_prompt:
                    matched_style = resolved
                    break

        if not matched_style or matched_style not in STYLE_PRESETS_DATA:
            matched_style = "warm_modern"  # Default fallback style in RoomAI

        preset = STYLE_PRESETS_DATA[matched_style]
        
        # Строим позитивные и негативные промпты
        pos = [preset["style_pos"], preset["lighting"]] + [f"{m} texture" for m in preset["materials"]]
        neg = ["cluttered", "deformed", "poorly lit"] + [f"{m}" for m in preset["forbidden_materials"]]

        logger.info(f"[TRACE: {trace_id or 'N/A'}] Applied local design preset for '{matched_style}' (LLM bypassed).")

        return SemanticStylePlan(
            style_name=matched_style,
            description=preset["description"],
            target_palette=preset["colors"],
            recommended_materials=preset["materials"],
            clashing_materials=preset["forbidden_materials"],
            lighting_profile=preset["lighting"],
            layout_rules=preset["rules"],
            positive_prompts=pos,
            negative_prompts=neg,
            furniture_vocabulary=preset.get("furniture_vocabulary", {}),
            decoration_vocabulary=preset.get("decoration_vocabulary", {})
        )
