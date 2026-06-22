from typing import List, Dict, Any
from pydantic import BaseModel, Field
from core.router.scene_specification import MaterialElement

class StyleProfile(BaseModel):
    style_name: str
    allowed_materials: List[MaterialElement] = Field(default_factory=list)
    forbidden_materials: List[str] = Field(default_factory=list)
    lighting_rules: List[str] = Field(default_factory=list)
    color_palette: List[str] = Field(default_factory=list)
    furniture_rules: List[str] = Field(default_factory=list)
    decor_rules: List[str] = Field(default_factory=list)
    
    # Vocabulary helper maps
    furniture_vocabulary: Dict[str, str] = Field(default_factory=dict)
    decoration_vocabulary: Dict[str, str] = Field(default_factory=dict)

STYLE_PROFILES: Dict[str, StyleProfile] = {
    "scandinavian": StyleProfile(
        style_name="scandinavian",
        allowed_materials=[
            MaterialElement(name="light oak", application="flooring", finish="oiled"),
            MaterialElement(name="pine wood", application="furniture"),
            MaterialElement(name="natural linen", application="curtains/bedding"),
            MaterialElement(name="wool knits", application="rugs/throws")
        ],
        forbidden_materials=["dark mahogany", "polished brass", "glossy gold", "shiny chrome", "polished plaster", "black leather", "neon plastics"],
        lighting_rules=["bright natural daylight", "soft diffused sun rays streaming from window"],
        color_palette=["soft white", "grey", "pale blue", "warm sand", "light ash"],
        furniture_rules=["low-profile functional shapes", "tapered wooden legs", "light fabric upholstery"],
        decor_rules=["simple ceramic pots", "green house plants", "chunky knit throws"],
        furniture_vocabulary={
            "sofa": "minimalist functional wooden sofa, cozy light grey fabric",
            "couch": "minimalist functional wooden sofa, cozy light grey fabric",
            "chair": "Nordic designer accent chair, light wood legs",
            "table": "light birch coffee table, clean design",
            "dining table": "clean light wood dining table",
            "bed": "simple wooden bed frame, light linen sheets",
            "cabinet": "clean light wood sideboard, minimalist hardware"
        },
        decoration_vocabulary={
            "rug": "cozy thick woven wool rug",
            "plant": "green house plants, minimalist ceramic pots",
            "lamp": "simple modern paper shade floor lamp",
            "art": "minimalist line art in light wood frames"
        }
    ),
    "japandi": StyleProfile(
        style_name="japandi",
        allowed_materials=[
            MaterialElement(name="light oak", application="flooring"),
            MaterialElement(name="bamboo", application="screens"),
            MaterialElement(name="washi paper", application="lamps"),
            MaterialElement(name="linen", application="upholstery"),
            MaterialElement(name="matte ceramics", application="decor")
        ],
        forbidden_materials=["chrome", "stainless steel", "glossy polished marble", "neon lighting", "brick walls", "heavy velvet"],
        lighting_rules=["soft natural daylight", "warm low-level ambient glow", "artful shadows"],
        color_palette=["cream", "soft beige", "warm neutrals", "sand", "charcoal black accents"],
        furniture_rules=["low-to-the-ground seating", "organic asymmetrical shapes", "wabi-sabi simple geometry"],
        decor_rules=["single delicate branch in stoneware vase", "bonsai tree", "tatami mats"],
        furniture_vocabulary={
            "sofa": "low-profile minimalist sofa, off-white boucle upholstery",
            "couch": "low-profile minimalist sofa, off-white boucle upholstery",
            "chair": "low-slung walnut accent chair with woven cane back",
            "table": "solid warm oak coffee table, organic wabi-sabi shape",
            "dining table": "honed travertine dining table, elegant modern base",
            "bed": "low-profile platform bed, raw oak frame, simple beige linens",
            "cabinet": "sleek oak sideboard with sliding slatted wooden doors"
        },
        decoration_vocabulary={
            "rug": "textured jute rug, natural fiber",
            "plant": "single zen bonsai tree or delicate branch in ceramic vase",
            "lamp": "washi paper pendant lamp, warm ambient glow"
        }
    ),
    "loft": StyleProfile(
        style_name="loft",
        allowed_materials=[
            MaterialElement(name="exposed brick", application="walls"),
            MaterialElement(name="raw concrete", application="flooring"),
            MaterialElement(name="structural steel", application="frames"),
            MaterialElement(name="reclaimed wood", application="furniture"),
            MaterialElement(name="distressed leather", application="sofa")
        ],
        forbidden_materials=["glossy gold", "shiny chrome", "plush velvet", "ornate moldings", "pastels", "white shippy-lacquered wood", "hygge textiles"],
        lighting_rules=["warm Edison bulbs", "moody low-key light", "industrial track spotlighting"],
        color_palette=["terracotta brick red", "iron black", "concrete grey", "weathered brown", "charcoal"],
        furniture_rules=["heavy blocky structures", "steel pipe legs", "distressed surfaces"],
        decor_rules=["exposed copper pipes", "large metal gear clocks", "technical blueprints on metal sheets"],
        furniture_vocabulary={
            "sofa": "deep chesterfield sofa, weathered brown leather",
            "couch": "deep chesterfield sofa, weathered brown leather",
            "chair": "vintage industrial iron-framed accent chair",
            "table": "heavy reclaimed wood coffee table, black steel legs",
            "dining table": "raw wood and metal pipe dining table",
            "bed": "industrial black iron pipe bed frame, dark grey linens",
            "cabinet": "distressed wood and iron wire mesh storage cabinet"
        },
        decoration_vocabulary={
            "rug": "distressed vintage pattern rug, faded colors",
            "plant": "large leafy fiddle-leaf fig in weathered concrete pot",
            "lamp": "adjustable matte black metal track lights, warm Edison bulbs"
        }
    ),
    "luxury": StyleProfile(
        style_name="luxury",
        allowed_materials=[
            MaterialElement(name="calacatta marble", application="flooring"),
            MaterialElement(name="polished brass", application="accent details"),
            MaterialElement(name="rich velvet", application="upholstery"),
            MaterialElement(name="dark walnut wood", application="furniture"),
            MaterialElement(name="silk", application="textiles")
        ],
        forbidden_materials=["raw concrete", "exposed brick", "rough pine wood", "cheap plastics", "distressed leather", "jute rugs"],
        lighting_rules=["warm golden glow", "cascading crystal chandelier highlights", "dramatic glowing accent LEDs"],
        color_palette=["emerald green", "navy blue", "deep charcoal", "royal gold", "pristine marble white"],
        furniture_rules=["curved designer silhouettes", "brass base supports", "tall tufted headboards"],
        decor_rules=["orchids in silver bowls", "ornate gold leaf frames", "crystal vases", "decorative metal trays"],
        furniture_vocabulary={
            "sofa": "plush curved designer sofa, rich emerald velvet upholstery",
            "couch": "plush curved designer sofa, rich emerald velvet upholstery",
            "chair": "elegant accent chair, polished brass base, velvet upholstery",
            "table": "premium Calacatta marble coffee table, gold brass details",
            "dining table": "polished marble dining table, gold brass inlay",
            "bed": "grandiose bed, tall tufted velvet headboard, silk sheets",
            "cabinet": "dark polished walnut credenza, inlaid brass details"
        },
        decoration_vocabulary={
            "rug": "thick high-pile silk rug, soft sheen",
            "plant": "luxurious white orchids in polished metallic bowl",
            "lamp": "grand crystal chandelier or modern cascading brass pendant"
        }
    ),
    "hotel_style": StyleProfile(
        style_name="hotel_style",
        allowed_materials=[
            MaterialElement(name="high-thread-count cotton", application="sheets"),
            MaterialElement(name="walnut veneer", application="furniture"),
            MaterialElement(name="polished chrome", application="fixtures"),
            MaterialElement(name="plush carpet", application="flooring")
        ],
        forbidden_materials=["distressed rustic wood", "exposed concrete", "neon lighting", "messy clutter-style decor"],
        lighting_rules=["symmetrical warm bedside reading spots", "soft under-bed LED nightlights"],
        color_palette=["crisp white", "warm greige", "soft taupe", "champagne gold", "deep navy accent"],
        furniture_rules=["symmetrical bedside layouts", "sleek built-in furniture", "symmetrical pair of tub chairs"],
        decor_rules=["pruned boxwood", "white roses in crystal vase", "identical silver photo frames"],
        furniture_vocabulary={
            "sofa": "neat tailor-made transitional sofa, classic grey fabric",
            "couch": "neat tailor-made transitional sofa, classic grey fabric",
            "chair": "symmetrical pair of sleek tub chairs, navy blue upholstery",
            "table": "symmetrical dark walnut side tables, glass top coffee table",
            "dining table": "elegant dark walnut dining table, brass trim",
            "bed": "king-size bed, tall upholstered headboard, crisp ironed white linens",
            "cabinet": "symmetrical built-in walnut wardrobe with brass handles"
        },
        decoration_vocabulary={
            "rug": "thick wall-to-wall plush carpet or large neat greige rug",
            "plant": "neatly pruned boxwood or white roses in crystal vase",
            "lamp": "symmetrical designer bedside lamps, warm white fabric shades"
        }
    ),
    "warm_modern": StyleProfile(
        style_name="warm_modern",
        allowed_materials=[
            MaterialElement(name="teak wood", application="furniture"),
            MaterialElement(name="travertine stone", application="coffee tables"),
            MaterialElement(name="bouclé fabric", application="upholstery"),
            MaterialElement(name="matte brass", application="lamps")
        ],
        forbidden_materials=["stark white minimalism", "neon colors", "rough untreated pine", "chrome fixtures"],
        lighting_rules=["warm golden hour sunlight", "low-level warm architectural lamps"],
        color_palette=["warm taupe", "terracotta", "olive green", "cream", "mustard yellow", "rich brown"],
        furniture_rules=["curved organic seating mixed with mid-century straight lines", "rounded corners"],
        decor_rules=["ceramic abstract sculptures", "earth-toned expressionist canvas art"],
        furniture_vocabulary={
            "sofa": "curved contemporary modular sofa, beige boucle upholstery",
            "couch": "curved contemporary modular sofa, beige boucle upholstery",
            "chair": "mid-century modern teak lounge chair, camel leather",
            "table": "organic travertine stone coffee table, soft rounded edges",
            "dining table": "mid-century modern teak dining table",
            "bed": "warm walnut wood bed frame, layered neutral linen bedding",
            "cabinet": "floating teak sideboard, clean mid-century lines"
        },
        decoration_vocabulary={
            "rug": "chunky knit wool rug, cream color",
            "plant": "leafy monstera plant in textured clay planter",
            "lamp": "sculptural brass floor lamp, warm indirect lighting"
        }
    )
}

# Add aliases for style mapping
STYLE_ALIASES = {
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
    "отель": "hotel_style"
}

def get_style_profile(style_name: str) -> StyleProfile:
    name_norm = style_name.lower().strip()
    resolved_key = STYLE_ALIASES.get(name_norm, name_norm)
    if resolved_key not in STYLE_PROFILES:
        return STYLE_PROFILES["warm_modern"]  # Default fallback
    return STYLE_PROFILES[resolved_key]
