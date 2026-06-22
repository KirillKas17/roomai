# PRODUCT DATA ACQUISITION LAYER (PDAL) V1

## SECTION 1 — SOURCE AUDIT

### 1. Ozon
- **API Type:** Official Seller API + Public API
- **Catalog API:** `/v3/catalog` - product search, `/v2/product/info` - details
- **Images:** ✅ Yes (multiple per product)
- **Prices:** ✅ Yes (dynamic pricing)
- **Attributes:** ✅ Yes (brand, dimensions, material, color, style)
- **Buy Links:** ✅ Yes (direct product URLs)
- **Stock Info:** ✅ Yes (available/out of stock)
- **Limits:** 5000 requests/min, requires partnership agreement

### 2. Wildberries
- **API Type:** Public API (unofficial) + Mobile API
- **Catalog:** `/api/catalog` endpoint
- **Images:** ✅ Yes (high quality, 5-8 per product)
- **Prices:** ✅ Yes (with discounts)
- **Attributes:** ✅ Partial (brand, material, color via parsing)
- **Buy Links:** ✅ Yes
- **Stock Info:** ✅ Yes (stock quantity)
- **Limits:** No official limits, rate-limit protection needed

### 3. Yandex Market
- **API Type:** Partner API (YML feeds)
- **Catalog:** YML/XML export feeds
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Yes (full specifications)
- **Buy Links:** ✅ Yes
- **Stock Info:** ✅ Yes
- **Limits:** Per-partner quotas

### 4. Divan.ru
- **API Type:** Public API available
- **Catalog:** `/api/catalog` REST endpoints
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Yes
- **Buy Links:** ✅ Yes
- **Stock Info:** ✅ Yes
- **Limits:** 1000 requests/hour

### 5. Hoff
- **API Type:** No official API, web scraping required
- **Catalog:** Website catalog parsing
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Partial
- **Buy Links:** ✅ Yes
- **Stock Info:** ✅ Yes (in stock status)

### 6. Askona
- **API Type:** No official API
- **Catalog:** Web scraping
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Partial
- **Buy Links:** ✅ Yes
- **Stock Info:** ✅ Yes

### 7. Leroy Merlin
- **API Type:** Public catalog API available
- **Catalog:** Product search and details endpoints
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Yes (full specs)
- **Buy Links:** ✅ Yes
- **Stock Info:** ✅ Yes

### 8. AllTools.ru
- **API Type:** No official API
- **Catalog:** Web parsing required
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Partial
- **Buy Links:** ✅ Yes

### 9. Petrovich.ru
- **API Type:** No official API
- **Catalog:** Web parsing
- **Images:** ✅ Yes
- **Prices:** ✅ Yes
- **Attributes:** ✅ Partial

---

## SECTION 2 — SOURCE PRIORITIZATION

### Tier A (MVP Required)
1. **Ozon** - Largest marketplace, official API, complete data
2. **Wildberries** - Highest traffic, good API coverage
3. **Yandex Market** - Structured feeds, reliable data

### Tier B (Post-MVP)
4. **Divan.ru** - Furniture specialist, good inventory
5. **Leroy Merlin** - Construction/interior focus
6. **Hoff** - Furniture/interior goods

### Tier C (Low Priority)
7. **Askona** - Limited to beds/mattresses
8. **AllTools.ru** - Construction focus, limited furniture
9. **Petrovich** - Regional coverage, limited online

---

## SECTION 3 — CONNECTOR ARCHITECTURE

```python
from abc import ABC, abstractmethod
from typing import Any

class BaseProductConnector(ABC):
    """Universal connector interface for all product sources."""
    
    @abstractmethod
    async def search(self, query: str, category: str, **filters) -> list[dict]:
        """Search products by query and category."""
        pass
    
    @abstractmethod
    async def get_product(self, product_id: str) -> dict | None:
        """Get single product details by ID."""
        pass
    
    @abstractmethod
    async def get_updates(self, updated_after: datetime) -> list[dict]:
        """Get products updated since timestamp."""
        pass
    
    @abstractmethod
    async def normalize(self, raw_product: dict) -> dict:
        """Convert source format to normalized format."""
        pass
    
    @property
    @abstractmethod
    def marketplace_name(self) -> str:
        """Return source identifier."""
        pass
```

---

## SECTION 4 — NORMALIZED PRODUCT MODEL

```json
{
  "product_id": "str",
  "source_id": "str",
  "title": "str",
  "category": "sofa|bed|table|chair|lamp|curtain|carpet|shelf|tv_stand|wall_light|socket|switch|plinth",
  "price": {
    "current": 0,
    "original": 0,
    "currency": "RUB"
  },
  "brand": "str",
  "images": [
    {
      "url": "str",
      "variant": "main|gallery|thumbnail",
      "width": 0,
      "height": 0
    }
  ],
  "description": "str",
  "attributes": {
    "material": ["str"],
    "color": ["str"],
    "style": ["str"],
    "dimensions": {
      "width": 0,
      "height": 0,
      "depth": 0
    },
    "features": ["str"]
  },
  "rating": {
    "value": 0.0,
    "count": 0
  },
  "url": "str",
  "marketplace": "ozon|wb|yandex|divan|hoff|leroymerlin",
  "availability": "in_stock|out_of_stock|limited",
  "last_updated": "ISO8601"
}
```

---

## SECTION 5 — IMAGE EXTRACTION STRATEGY

### Primary Image Selection
- First image with white/transparent background
- Highest resolution available
- Product fully visible

### CLIP Image Selection
- All images except thumbnails
- High-quality front views
- Lifestyle images prioritized for style matching

### Gallery Images
- All images sorted by resolution
- At least 3 images per product
- Include detail shots

---

## SECTION 6 — LOCAL PRODUCT CATALOG

```sql
CREATE TABLE products (
    id UUID PRIMARY KEY,
    source_id TEXT NOT NULL,
    marketplace TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    price_current INTEGER,
    price_original INTEGER,
    brand TEXT,
    dimensions JSONB,
    material TEXT,
    color TEXT,
    style TEXT,
    description TEXT,
    rating_value DECIMAL(3,2),
    rating_count INTEGER,
    url TEXT,
    availability TEXT,
    image_main TEXT,
    image_gallery TEXT[],
    embedding VECTOR(512),
    last_updated TIMESTAMP,
    INDEX idx_marketplace (marketplace),
    INDEX idx_category (category),
    INDEX idx_price (price_current)
);
```

---

## SECTION 7 — UPDATE STRATEGY

| Field | Frequency | Rationale |
|-------|-----------|-----------|
| price | 6 hours | Prices change frequently on marketplaces |
| availability | 12 hours | Stock fluctuates but not real-time critical |
| rating | daily | Ratings change slowly |
| characteristics | weekly | Specs rarely change |
| images | weekly | Images rarely updated |

---

## SECTION 8 — DUPLICATE DETECTION

```
Algorithm:
1. Normalize titles (lowercase, remove stopwords)
2. Extract brand from both products
3. Compare dimensions (±5cm tolerance)
4. Compare image embeddings (cosine similarity > 0.95)
5. If similarity stack > threshold → mark as duplicate
```

---

## SECTION 9 — PRODUCT SEARCH STRATEGY

```text
Object Detection
→ Attribute Extraction (color, style, material)
→ Search Query Generation
  Format: "category color style material"
  Example: "sofa beige scandinavian fabric straight"
→ Multi-connector parallel search
→ Normalize results
→ Deduplicate
→ Rank by score
```

---

## SECTION 10 — FUTURE EXPANSION

Abstract connector pattern allows adding new sources without core changes:

```python
# New connectors implement same interface
class AmazonConnector(BaseProductConnector): ...
class IKEAConnector(BaseProductConnector): ...
class WayfairConnector(BaseProductConnector): ...
```

Only configuration changes required for new marketplaces.