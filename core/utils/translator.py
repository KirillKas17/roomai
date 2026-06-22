import re
import httpx
import asyncio
from core.config.loader import get_config
from core.logging.logger import get_logger

logger = get_logger()

# Curated local dictionary for interior design terms, colors, styles, rooms, objects, and actions.
# Matches common Russian declensions and stems.
TRANSLATION_DICT = {
    # Multi-word Phrases
    "скандинавский стиль": "scandinavian style",
    "скандинавском стиле": "scandinavian style",
    "современный стиль": "modern style",
    "минималистичный стиль": "minimalist style",
    "классический стиль": "classic style",
    "светлые тона": "light tones",
    "темные тона": "dark tones",
    "белый кожаный диван": "white leather sofa",
    "черный кожаный диван": "black leather sofa",
    "комнатное растение": "indoor plant",
    "комнатные растения": "indoor plants",
    "теплый современный": "warm modern",
    "холодный современный": "cool modern",
    "темно-серый": "dark gray",
    "светло-серый": "light gray",

    # Verbs / Actions
    "замени": "replace",
    "заменить": "replace",
    "замена": "replace",
    "поменяй": "replace",
    "поменять": "replace",
    "удали": "remove",
    "удалить": "remove",
    "убрать": "remove",
    "убери": "remove",
    "удаление": "remove",
    "добавь": "add",
    "добавить": "add",
    "добавление": "add",
    "покрась": "recolor",
    "покрасить": "recolor",
    "перекрасить": "recolor",
    "перекрась": "recolor",

    # Styles
    "скандинавский": "scandinavian",
    "скандинавском": "scandinavian",
    "скандинавская": "scandinavian",
    "скандинавское": "scandinavian",
    "сканди": "scandinavian",
    "джапанди": "japandi",
    "японский": "japanese",
    "лофт": "loft",
    "лофте": "loft",
    "минимализм": "minimalism",
    "минималистичный": "minimalist",
    "минималистичном": "minimalist",
    "минималистичная": "minimalist",
    "минималистичное": "minimalist",
    "индустриальный": "industrial",
    "индустриальном": "industrial",
    "промышленный": "industrial",
    "прованс": "provence",
    "провансе": "provence",
    "классический": "classic",
    "классическом": "classic",
    "классика": "classic",
    "современный": "modern",
    "современном": "modern",
    "современная": "modern",
    "современное": "modern",
    "теплый": "warm",
    "теплом": "warm",
    "теплая": "warm",
    "уютный": "cozy",
    "уютном": "cozy",
    "уютная": "cozy",
    "роскошный": "luxury",
    "роскошном": "luxury",
    "роскошь": "luxury",
    "неоклассика": "neoclassic",
    "неоклассический": "neoclassic",
    "бохо": "boho",
    "шале": "chalet",
    "рустик": "rustic",
    "хай-тек": "high-tech",
    "хайтек": "high-tech",
    "эко": "eco-style",
    "экологичный": "eco-style",

    # Rooms
    "гостиная": "living room",
    "гостиную": "living room",
    "гостиной": "living room",
    "спальня": "bedroom",
    "спальни": "bedroom",
    "спальню": "bedroom",
    "спальне": "bedroom",
    "кухня": "kitchen",
    "кухни": "kitchen",
    "кухню": "kitchen",
    "кухне": "kitchen",
    "ванная": "bathroom",
    "ванную": "bathroom",
    "ванной": "bathroom",
    "детская": "kids room",
    "детскую": "kids room",
    "детской": "kids room",
    "кабинет": "study room",
    "кабинета": "study room",
    "балкон": "balcony",
    "балкона": "balcony",
    "коридор": "hallway",
    "коридоре": "hallway",
    "туалет": "toilet",
    "столовая": "dining room",
    "столовую": "dining room",
    "столовой": "dining room",

    # Objects
    "диван": "sofa",
    "диваны": "sofas",
    "дивана": "sofa",
    "диваном": "sofa",
    "софа": "sofa",
    "кресло": "armchair",
    "кресла": "armchairs",
    "креслом": "armchair",
    "стул": "chair",
    "стулья": "chairs",
    "стула": "chair",
    "стульев": "chairs",
    "стол": "table",
    "столы": "tables",
    "стола": "table",
    "кровать": "bed",
    "кровати": "bed",
    "кроватью": "bed",
    "шкаф": "wardrobe",
    "шкафы": "wardrobes",
    "шкафа": "wardrobe",
    "гардероб": "wardrobe",
    "тумбочка": "bedside table",
    "тумбочки": "bedside tables",
    "тумба": "bedside table",
    "комод": "dresser",
    "комоды": "dressers",
    "полка": "shelf",
    "полки": "shelves",
    "ковер": "rug",
    "ковры": "rugs",
    "ковра": "rug",
    "штора": "curtains",
    "шторы": "curtains",
    "занавески": "curtains",
    "люстра": "chandelier",
    "люстры": "chandelier",
    "лампа": "lamp",
    "лампы": "lamps",
    "светильник": "lamp",
    "светильники": "lamps",
    "торшер": "floor lamp",
    "торшеры": "floor lamps",
    "бра": "wall lamp",
    "растение": "plant",
    "растения": "plants",
    "цветок": "plant",
    "цветы": "plants",
    "картина": "painting",
    "картины": "paintings",
    "зеркало": "mirror",
    "зеркала": "mirrors",
    "телевизор": "TV",
    "тв": "TV",
    "камин": "fireplace",
    "окно": "window",
    "окна": "windows",
    "дверь": "door",
    "двери": "doors",
    "стена": "wall",
    "стены": "walls",
    "стену": "wall",
    "пол": "floor",
    "полы": "floor",
    "потолок": "ceiling",

    # Colors
    "белый": "white",
    "белая": "white",
    "белое": "white",
    "белые": "white",
    "черный": "black",
    "черная": "black",
    "черное": "black",
    "черные": "black",
    "серый": "gray",
    "серая": "gray",
    "серое": "gray",
    "серые": "gray",
    "бежевый": "beige",
    "бежевая": "beige",
    "бежевое": "beige",
    "бежевые": "beige",
    "коричневый": "brown",
    "коричневая": "brown",
    "коричневое": "brown",
    "коричневые": "brown",
    "зеленый": "green",
    "зеленая": "green",
    "зеленое": "green",
    "зеленые": "green",
    "синий": "blue",
    "синяя": "blue",
    "синее": "blue",
    "синие": "blue",
    "голубой": "blue",
    "голубая": "blue",
    "голубое": "blue",
    "голубые": "blue",
    "желтый": "yellow",
    "желтая": "yellow",
    "желтое": "yellow",
    "желтые": "yellow",
    "красный": "red",
    "красная": "red",
    "красное": "red",
    "красные": "red",
    "оранжевый": "orange",
    "оранжевая": "orange",
    "оранжевое": "orange",
    "розовый": "pink",
    "розовая": "pink",
    "розовое": "pink",
    "фиолетовый": "purple",
    "фиолетовая": "purple",
    "золотой": "gold",
    "золотая": "gold",
    "золотое": "gold",
    "серебряный": "silver",
    "серебряная": "silver",

    # Materials
    "дерево": "wood",
    "деревянный": "wooden",
    "деревянная": "wooden",
    "деревянное": "wooden",
    "деревянные": "wooden",
    "металл": "metal",
    "металлический": "metal",
    "металлическая": "metal",
    "металлические": "metal",
    "стекло": "glass",
    "стеклянный": "glass",
    "стеклянная": "glass",
    "стеклянные": "glass",
    "кожа": "leather",
    "кожаный": "leather",
    "кожаная": "leather",
    "кожаное": "leather",
    "кожаные": "leather",
    "камень": "stone",
    "каменный": "stone",
    "каменная": "stone",
    "каменные": "stone",
    "мрамор": "marble",
    "мраморный": "marble",
    "mраморная": "marble",
    "мраморные": "marble",
    "бетон": "concrete",
    "бетонный": "concrete",
    "бетонная": "concrete",
    "бетонные": "concrete",
    "кирпич": "brick",
    "кирпичный": "brick",
    "кирпичная": "brick",
    "кирпичные": "brick",
    "ткань": "fabric",
    "тканевый": "fabric",
    "тканевая": "fabric",
    "тканевые": "fabric",
    "пластик": "plastic",
    "пластиковый": "plastic",
    "пластиковая": "plastic",
    "бархат": "velvet",
    "бархатный": "velvet",
    "бархатная": "velvet",
    "лен": "linen",
    "льняной": "linen",
    "льняная": "linen",
    "гипс": "plaster",
    "гипсовый": "plaster",

    # Prepositions / Conjunctions / Particles
    "на": "with",
    "в": "in",
    "с": "with",
    "для": "for",
    "из": "of",
    "и": "and",
    "или": "or",
    "без": "without",

    # Adjectives / Descriptors
    "светлый": "light",
    "светлая": "light",
    "светлое": "light",
    "светлые": "light",
    "темный": "dark",
    "темная": "dark",
    "темное": "dark",
    "темные": "dark",
    "новый": "new",
    "новые": "new",
    "старый": "old",
    "старая": "old",
    "старое": "old",
    "старые": "old",
    "большой": "large",
    "большая": "large",
    "большое": "large",
    "большие": "large",
    "маленький": "small",
    "маленькая": "small",
    "маленькое": "small",
    "маленькие": "small",
    "круглый": "round",
    "круглая": "round",
    "круглое": "round",
    "круглые": "round",
    "квадратный": "square",
    "квадратная": "square",
    "квадратное": "square",
    "квадратные": "square",
    "высокий": "high",
    "высокая": "high",
    "высокие": "high",
    "низкий": "low",
    "низкая": "low",
    "низкие": "low",
    "широкий": "wide",
    "широкая": "wide",
    "широкие": "wide",
    "узкий": "narrow",
    "узкая": "narrow",
    "узкие": "narrow",
    "красивый": "beautiful",
    "красивая": "beautiful",
    "красивое": "beautiful",
    "красивые": "beautiful",
    "стильный": "stylish",
    "стильная": "stylish",
    "стильное": "stylish",
    "стильные": "stylish",
    "удобный": "comfortable",
    "удобная": "comfortable",
    "удобное": "comfortable",
    "удобные": "comfortable",
    "мягкий": "soft",
    "мягкая": "soft",
    "мягкое": "soft",
    "мягкие": "soft",
    "твердый": "hard",
    "твердая": "hard",
    "пустой": "empty",
    "пустая": "empty",
    "пустое": "empty",
    "полный": "full",
    "полная": "full",
}


class OfflineTranslator:

    @classmethod
    def _translate_locally(cls, text: str) -> str:
        """Translates Russian text to English word-by-word/phrase-by-phrase using local dictionary."""
        sorted_keys = sorted(TRANSLATION_DICT.keys(), key=len, reverse=True)
        result = text.lower()
        
        # Replace phrases and words using regex word boundaries
        for key in sorted_keys:
            escaped_key = re.escape(key)
            pattern = rf"\b{escaped_key}\b"
            result = re.sub(pattern, TRANSLATION_DICT[key], result)
            
        return result

    @classmethod
    async def _translate_online(cls, text: str) -> str:
        """Tries to translate text using Google Translate's free API with a short timeout and trust_env=False."""
        url = "https://translate.googleapis.com/translate_a/single"
        params = {
            "client": "gtx",
            "sl": "ru",
            "tl": "en",
            "dt": "t",
            "q": text
        }
        
        async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
            response = await client.get(url, params=params)
            if response.status_code == 200:
                data = response.json()
                if data and isinstance(data, list) and len(data) > 0 and data[0]:
                    translated = "".join([item[0] for item in data[0] if item and len(item) > 0 and item[0]])
                    return translated.strip()
        raise Exception("Online translation returned non-200 or invalid data")

    @classmethod
    async def translate_ru_to_en(cls, text: str) -> str:
        if not text or not text.strip():
            return text

        # Check if text contains Cyrillic characters to avoid unnecessary translation
        has_cyrillic = any(ord(c) > 127 for c in text)
        if not has_cyrillic:
            return text

        config = get_config()
        if config.get("app.mock_mode", False):
            logger.info(f"[Translator] Mock mode active. Performing local dictionary translation.")
            return cls._translate_locally(text)

        try:
            # Try fast online translation first
            logger.info(f"[Translator] Translating prompt online: '{text}'")
            translated = await cls._translate_online(text)
            logger.info(f"[Translator] Online translation success: '{text}' -> '{translated}'")
            return translated
        except Exception as e:
            logger.warning(
                f"[Translator] Online translation failed: {e}. "
                f"Falling back to local dictionary-based translation."
            )
            translated = cls._translate_locally(text)
            logger.info(f"[Translator] Local translation fallback result: '{text}' -> '{translated}'")
            return translated
