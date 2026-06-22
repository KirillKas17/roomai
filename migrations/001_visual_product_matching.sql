-- RoomAI RPIL visual-priority product matching migration
-- PostgreSQL + pgvector. Apply only after installing pgvector extension.

CREATE EXTENSION IF NOT EXISTS vector;

-- Existing catalog remains the source of product metadata.
-- New embedding table keeps vector data separate and indexable.
CREATE TABLE IF NOT EXISTS product_embeddings (
    id BIGSERIAL PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES catalog_items(product_id) ON DELETE CASCADE,
    clip_source TEXT NOT NULL DEFAULT 'clip_vit_b32',
    clip_vector VECTOR(512) NOT NULL,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    image_url TEXT,
    gallery_count INTEGER NOT NULL DEFAULT 1,
    normalized BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_product_embeddings_product_id
    ON product_embeddings(product_id);

CREATE INDEX IF NOT EXISTS ix_product_embeddings_category
    ON product_embeddings((attributes->>'category'));

CREATE INDEX IF NOT EXISTS ix_product_embeddings_style
    ON product_embeddings((attributes->>'style'));

CREATE INDEX IF NOT EXISTS ix_product_embeddings_color
    ON product_embeddings((attributes->>'color'));

-- HNSW is preferred for small VPS + low latency. Use IVFFLAT for very large catalogs.
CREATE INDEX IF NOT EXISTS ix_product_embeddings_clip_hnsw
    ON product_embeddings USING hnsw (clip_vector vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Optional IVFFLAT alternative:
-- CREATE INDEX IF NOT EXISTS ix_product_embeddings_clip_ivfflat
--     ON product_embeddings USING ivfflat (clip_vector vector_cosine_ops)
--     WITH (lists = 100);

-- Fast top-N visual retrieval query.
-- Bind :query_vector as a JSON/array literal cast to vector, e.g. '[0.1,...]'::vector.
-- SELECT p.*, e.clip_source, e.clip_vector <=> :query_vector AS visual_distance
-- FROM product_embeddings e
-- JOIN catalog_items p ON p.product_id = e.product_id
-- WHERE e.attributes->>'category' = :category
-- ORDER BY e.clip_vector <=> :query_vector
-- LIMIT 50;
