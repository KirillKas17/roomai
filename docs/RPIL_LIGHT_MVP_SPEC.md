# RPIL LIGHT MVP — Architecture Specification

## System Overview
Minimal viable product for Russian market interior-to-retail recommendation system.
No heavy infrastructure (Kafka/Flink/Triton). CPU-only inference.

## Stack
- FastAPI (API layer)
- PostgreSQL (data persistence)
- Redis (optional caching)
- Python ML (YOLOv8, CLIP on CPU)

---

## 1. INPUT PIPELINE

### 1.1 Image Understanding Layer

```
Input: Interior image
↓
Step 1: Object Detection (YOLOv8/R-TDETR)
Output:
[
  {"class": "sofa", "bbox": [x1,y1,x2,y2], "confidence": 0.92},
  {"class": "bed", "bbox": [...], "confidence": 0.87},
  {"class": "table", "bbox": [...], "confidence": 0.85}
]
↓
Step 2: Scene Graph Builder
Relations: sofa→living_room, lamp→sofa
Style detection: modern/scandinavian/minimal/loft
↓
Step 3: CLIP Embedding (optional)
512-d embedding per object for similarity retrieval
```

### 1.2 Preprocessing
- Resize to 1024px max dimension
- Optional denoise
- Background normalization

---

## 2. DATA SOURCES

### 2.1 Marketplace Connectors

```
Ozon API Connector:
- products, prices, availability
- images, product cards
- category mapping

Wildberries Connector:
- product cards, categories
- prices, ratings
- size/color variants

Yandex Market Connector:
- product cards, clid tracking
- availability status
```

### 2.2 Search Fallback

If APIs unavailable:
- Yandex Search API
- Image search by query
- Reverse image search (if available)

### 2.3 Standardized Data Format

```json
{
  "product_id": "string",
  "title": "string",
  "category": "sofa|bed|table|lighting|decor",
  "price": 19990,
  "images": ["url"],
  "url": "buy_link",
  "marketplace": "ozon|wb|yandex",
  "attributes": {
    "material": "",
    "color": "",
    "style": ""
  }
}
```

---

## 3. MATCHING LOGIC (LIGHT VERSION)

### 3.1 Retrieval
- Category filter (hard rule)
- Price range ±30% (optional)
- CLIP cosine similarity (optional)

### 3.2 Ranking Score

```
score =
  0.5 * image_similarity +
  0.2 * price_match +
  0.2 * category_match +
  0.1 * popularity
```

---

## 4. OBJECT ACTIONS SYSTEM

For each detected object:

```json
{
  "actions": ["replace", "remove", "move", "view_variants"]
}
```

---

## 5. MODES

### MODE A — FULL ROOM
- Analyze entire scene
- All objects → products
- Total price calculation

### MODE B — SINGLE OBJECT
- Only selected object
- Fast match only
- Minimal load

---

## 6. PRICE ENGINE

Functions:
- Calculate total room cost
- Group by categories
- Show cheapest variant
- Recommended bundle

---

## 7. OUTPUT FORMAT

```json
{
  "scene_id": "string",
  "objects": [
    {
      "type": "sofa",
      "bbox": [x1,y1,x2,y2],
      "products": [
        {
          "product_id": "",
          "title": "",
          "price": 0,
          "buy_url": "",
          "marketplace": "",
          "score": 0.0
        }
      ],
      "actions": ["replace", "remove", "move"]
    }
  ],
  "total_estimated_price": 0
}
```

---

## 8. UI LAYOUT

```
LEFT PANEL          |  RIGHT PANEL
Interior image      |  Products list (scroll)
with bounding boxes |  Card: image, price,
Click object →    |  marketplace badge,
selection         |  buttons: Buy, Details, Replace
```

---

## 9. IMPLEMENTATION PRIORITY

1. Object detection (YOLOv8)
2. Marketplace connectors (Ozon/WB)
3. Matching logic
4. Price aggregation
5. UI integration