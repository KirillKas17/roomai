# Product Discovery Layer — Architecture Specification

## Overview

The Product Discovery Layer is a lightweight, practical system for finding real products from Russian marketplaces based on detected objects in interior images.

## Goals

1. Detect objects in interior scenes
2. Find matching real products from Russian marketplaces
3. Present products with prices, images, and purchase links
4. Support both full-room and single-object modes

## Architecture

```
Input Image
↓
Object Detection (YOLO/Scene Analysis)
↓
Object Features (CLIP, colors, material)
↓
Product Search (all connectors)
↓
Normalization + Deduplication
↓
Simple Ranking
↓
Product Recommendations
```

## Core Principles

- **No heavy ML**: CPU-only inference, no GPU required
- **No complex ranking**: Simple scoring formula
- **No distributed system**: Single service, no Kafka/Flink
- **Marketplace-first**: Connectors for real Russian marketplaces
- **Object-linked**: Every product tied to a specific object_id

## Components

### 1. Object Detection
- YOLOv8 or RT-DETR on CPU
- Output: bbox, category, confidence

### 2. Feature Extraction
- CLIP embedding (512-d)
- Dominant colors
- Material inference (heuristic)
- Style inference (heuristic)

### 3. Connectors
- Ozon
- Wildberries
- Yandex Market

### 4. Product Catalog
- PostgreSQL storage
- Images, prices, attributes
- Embeddings for similarity search

### 5. Search & Ranking
- Category filter
- Price range ±30%
- CLIP similarity
- Simple weighted score

## Data Model

```json
{
  "object_id": "string",
  "category": "sofa",
  "source_image": "url",
  "products": [
    {
      "product_id": "string",
      "title": "string",
      "image": "url",
      "price": 0,
      "marketplace": "ozon",
      "rating": 0.0,
      "buy_url": "url",
      "details": {}
    }
  ],
  "actions": ["replace", "remove", "move", "view_variants"]
}
```

## Modes

### Full Room Mode
- Analyze all objects
- Search products for each object
- Calculate total price

### Single Object Mode
- Analyze only selected object
- Fast response
- Minimal load

## Future Extensions

- Real API integrations
- Affiliate tracking
- Price history
- More marketplaces (Divan, Hoff, Leroy Merlin)
- CLIP embedding computation
- Real duplicate detection
