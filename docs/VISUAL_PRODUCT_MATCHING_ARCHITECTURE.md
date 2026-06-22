# Visual-Priority Product Matching Architecture

## Goal

Fix the business-critical mismatch where AI generation shows one visual object, but product matching returns another object that only matches text like "gray scandinavian sofa".

The new system treats **CLIP visual similarity as the primary ranking signal** and uses attributes only for filtering, explanation, and lightweight reranking.

---

## Architecture Diagram

```text
User / AI Interior Image
        |
        v
[Scene Graph + YOLO/SAM]
        |
        v
[Object Crop Service]
        |
        v
[CLIP Scene Object Encoder]
        |
        v
Scene Object Embedding normalized float[512]
        |
        +-----------------------------+
                                      v
[Product Catalog Ingestion Pipeline]
        |
        +--> load product main image + optional gallery
        +--> CLIP product encoder
        +--> normalized product embedding
        +--> structured attributes JSONB
        +--> PostgreSQL product_embeddings
                                      |
                                      v
[Hybrid Visual Matcher]
        |
        +--> TOP 50 candidates by cosine similarity
        +--> attribute filter / boost
        +--> price + availability boost
        +--> visual consistency hard filter
        |
        v
TOP 10-20 visually similar marketplace products
```

---

## Two-Layer Product Representation

### A. Visual Layer — Primary Truth

For every scene object:

```text
CLIP(image_crop_of_object) -> normalized vector
```

For every product:

```text
CLIP(main_image) OR average_pool(CLIP(main_image + gallery_images)) -> normalized vector
```

Stored as:

```json
{
  "product_id": "ozon_123",
  "clip_source": "clip_vit_b32",
  "clip_vector": [0.012, -0.041, "..."],
  "normalized": true,
  "attributes": {
    "category": "sofa",
    "shape": {
      "armrest": "rounded",
      "legs": "wooden",
      "backrest": "low",
      "cushions": "soft"
    },
    "style": "scandinavian",
    "color": "grey",
    "material": ["fabric"],
    "dimensions": {
      "width": 220,
      "depth": 90
    }
  }
}
```

### B. Attribute Layer — Secondary

Attributes are not the main ranking signal. They are used for:

1. Hard visual consistency filtering.
2. Explanation generation.
3. Small score boost/penalty.
4. Budget and availability filtering.

---

## Matching Formula

```text
score =
    0.65 * cosine_similarity(CLIP_scene, CLIP_product)
  + 0.25 * attribute_match_score
  + 0.10 * price_availability_score
```

Default weights live in:

```text
core/product_intelligence/visual_matching.py
```

---

## Visual Consistency Filter

Hard reject when high-signal shape attributes are known and mismatched:

```text
armrest mismatch -> reject
legs mismatch -> reject
backrest mismatch -> reject
```

Unknown attributes do not reject the product. This prevents over-filtering while still blocking obvious visual mismatches.

---

## Search Strategy

Current text-first flow:

```text
text query -> marketplace search -> product list
```

New visual-first flow:

```text
AI object crop -> CLIP embedding -> vector search TOP 50 -> attribute rerank -> TOP 10-20
```

This is the core conversion fix.

---

## Python Pseudo-Code

```python
async def match_visual_object(scene_object, catalog_session, clip):
    crop = crop_object_from_image(
        image_path=scene_object.image_path,
        bbox=scene_object.bbox,
        image_size=scene_object.image_size
    )

    scene_vector = normalize(await clip.encode_image(crop))

    candidates = await vector_search(
        session=catalog_session,
        query_vector=scene_vector,
        category=scene_object.type,
        top_n=50
    )

    ranked = []
    for product in candidates:
        if not visual_consistency_filter(scene_object.shape, product.attributes.shape):
            continue

        visual = cosine(scene_vector, product.clip_vector)
        attrs = attribute_match_score(scene_object.attributes, product.attributes)
        price = price_score(product.price, scene_object.target_price)

        score = 0.65 * visual + 0.25 * attrs + 0.10 * price
        ranked.append((product, score))

    return sorted(ranked, key=lambda x: x[1], reverse=True)[:20]
```

---

## DB Schema SQL

See:

```text
migrations/001_visual_product_matching.sql
```

Key table:

```sql
CREATE TABLE product_embeddings (
    product_id TEXT NOT NULL REFERENCES catalog_items(product_id),
    clip_source TEXT NOT NULL DEFAULT 'clip_vit_b32',
    clip_vector VECTOR(512) NOT NULL,
    attributes JSONB NOT NULL DEFAULT '{}',
    normalized BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

Index:

```sql
CREATE INDEX ix_product_embeddings_clip_hnsw
    ON product_embeddings USING hnsw (clip_vector vector_cosine_ops);
```

---

## Embedding Pipeline

### Product Ingestion

1. Load product main image.
2. Load optional gallery images.
3. Encode each image with CLIP.
4. Average-pool gallery embeddings.
5. Normalize final vector.
6. Extract attributes from title + optional vision/LLM layer.
7. Store vector in `product_embeddings`.

Implemented in:

```text
core/product_intelligence/catalog.py
```

### Scene Object Matching

1. Detect object with YOLO/SAM.
2. Crop object from scene image by bbox.
3. Encode crop with CLIP.
4. Retrieve visually similar products.
5. Apply attribute and price reranking.

Implemented in:

```text
core/product_intelligence/matching.py
core/product_intelligence/visual_matching.py
```

---

## Migration Plan From Text-Based System

### Phase 1 — Safe Compatibility

- Keep existing `catalog_items` table.
- Store embeddings in `product_embeddings`.
- Keep existing `/products/match` API shape.
- Add optional score breakdown fields:
  - `visual_score`
  - `attribute_score`
  - `price_score`

### Phase 2 — Backfill

- Run offline job over catalog.
- For each product:
  - encode main image
  - encode gallery images if present
  - average-pool
  - normalize
  - write to `product_embeddings`

### Phase 3 — Runtime Switch

- `/products/match` uses CLIP scene object embedding as primary signal.
- Text/title remains fallback only when image crop is unavailable.

### Phase 4 — Hard Visual Filter

- Enable shape hard constraints.
- Reject obvious mismatches before final ranking.

---

## MVP Scope: 2-4 Weeks

### Week 1

- pgvector migration.
- CLIP ingestion pipeline.
- Product embedding backfill script.
- Unit tests for embedding normalization and crop logic.

### Week 2

- Visual-first `/products/match`.
- TOP 50 vector retrieval.
- Hybrid reranking with 0.65 / 0.25 / 0.10 weights.
- Score breakdown in API response.

### Week 3

- Attribute extraction schema.
- Visual consistency filter.
- Gallery average pooling.
- Redis caching for scene object embeddings.

### Week 4

- Marketplace connector integration.
- Latency profiling.
- HNSW index tuning.
- Production monitoring and fallback behavior.

---

## Current Implementation Status

Implemented in this codebase:

- CLIP provider with HF fallback: `core/product_intelligence/catalog.py`
- Visual crop helper: `core/product_intelligence/visual_matching.py`
- Normalized embedding utilities: `core/product_intelligence/visual_matching.py`
- Hybrid scoring weights: `core/product_intelligence/visual_matching.py`
- Visual consistency filter: `core/product_intelligence/visual_matching.py`
- Matching integration: `core/product_intelligence/matching.py`
- Gallery average pooling during ingestion: `core/product_intelligence/catalog.py`
- API score breakdown fields: `api/dto/products.py`, `api/routes/products.py`
- SQL migration: `migrations/001_visual_product_matching.sql`

Remaining production work:

- Apply pgvector migration.
- Run offline product embedding backfill.
- Replace JSON embedding storage with `product_embeddings` vector lookup for large catalogs.
- Add Redis cache for scene object embeddings.
- Connect real Ozon/WB/Yandex product images into ingestion.
