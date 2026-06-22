# RoomAI Final System Integration Audit — Targeted Verification

## Проверка №1 — dominance_map до финального промпта

### Trace

```
generation_stage.py
  dominance_map = dominance_engine.compute_dominance(hierarchy)
  design_intent_profile.dominance_map = dominance_map

→ IntentExpansionLayer.expand()
  → brief.dominance_map = dict(dip.dominance_map)

→ PromptComposer.compose()
  → receives dominance_map
  → _format_dominance_layer(dominance_map)
  → adds "visual dominance — ..." segment to final prompt

→ Final Prompt
  → dominance_map is included when dominant material/lighting or conflicts exist
```

### Evidence

- `core/pipeline/stages/generation_stage.py:703` — dominance_map stored in design_intent_profile
- `core/router/intent_expansion_layer.py:52-53` — DesignBrief carries dominance_map
- `core/router/intent_expansion_layer.py:289-290` — dominance_map copied from DesignIntentProfile
- `core/router/prompt_composer.py:189-214` — dominance_map formatted into prompt layer
- `core/router/prompt_composer.py:367-379` — dominance_layer included in final prompt layers
- `core/pipeline/stages/generation_stage.py:837-838` — generation passes dominance_map to PromptComposer

### Answer: YES

**dominance_map is now used in rendering.**

It is formatted as a visual dominance prompt layer and passed through the generation pipeline.

---

## Проверка №2 — hierarchical_data до финального промпта

### Trace

```
generation_stage.py
  hierarchy = hierarchy_engine.structure(design_intent_profile.model_dump())
  deduped_hierarchy = deduplicator.deduplicate_hierarchy(hierarchy)
  design_intent_profile.hierarchical_data = deduped_hierarchy

→ IntentExpansionLayer.expand()
  → reads hierarchical_data
  → merges hierarchy fields into DesignBrief
  → brief.hierarchy_data = dict(hierarchical)

→ PromptComposer.compose()
  → receives design_hierarchy
  → _format_hierarchy_layer(design_hierarchy, dominance_map)
  → adds "design hierarchy — ..." segment to final prompt

→ Final Prompt
  → hierarchy is included with bucket labels and dominance weights
```

### Evidence

- `core/pipeline/stages/generation_stage.py:702` — hierarchical_data stored
- `core/router/intent_expansion_layer.py:52` — DesignBrief carries hierarchy_data
- `core/router/intent_expansion_layer.py:289` — hierarchy_data copied from DesignIntentProfile
- `core/router/prompt_composer.py:153-186` — hierarchy formatted into prompt layer
- `core/router/prompt_composer.py:367-379` — hierarchy_layer included in final prompt layers
- `core/pipeline/stages/generation_stage.py:837-838` — generation passes hierarchy_data to PromptComposer

### Answer: YES

**hierarchy is now used as a hierarchy in rendering.**

It is no longer only flattened into DesignBrief fields; PromptComposer receives and renders the structured buckets.

---

## Проверка №3 — Реальное состояние PDAL

### Search Results

| Term | Matches | Location |
|------|---------|----------|
| ProductDiscoveryService | 3 | test_product_discovery.py, api/routes/product_discovery.py, core/pipeline/stages/generation_stage.py |
| product_discovery | 5 | main.py, generation_stage.py, product_discovery route |
| ProductDataAcquisitionLayer | 0 | Not found |

### Production Usage

- `ProductDiscoveryService` is now called from `core/pipeline/stages/generation_stage.py`.
- `api/routes/product_discovery.py` is registered in `main.py`.
- Product discovery results are stored in:

```
task.result["metadata"]["product_discovery"]
```

### Route Registration

- `core/pipeline/stages/generation_stage.py:280` — product discovery helper added
- `core/pipeline/stages/generation_stage.py:657` — fast preview writes product_discovery metadata
- `core/pipeline/stages/generation_stage.py:1484` — final generation writes product_discovery metadata
- `main.py:395` — product_discovery route registered

```
/api/v1/product-discovery/discover
```

### Object Linkage

- Product discovery recommendations are generated per detected scene object.
- Each recommendation includes:

```
object_id
category
source_image
actions
bbox
mask
products[]
```

### Answer: CONNECTED

**PDAL now affects user-facing generation results through task metadata.**

Evidence:
1. ProductDiscoveryService is called from generation_stage.py.
2. product_discovery route is registered in main.py.
3. product_discovery metadata is written into task.result.
4. Recommendations are linked by object_id.

---

## Итоговый статус

| Check | Status | Evidence |
|-------|--------|----------|
| dominance_map used in rendering | YES | PromptComposer renders dominance_layer |
| hierarchical_data used in rendering | YES | PromptComposer renders hierarchy_layer |
| PDAL affects user results | YES | task.result.metadata.product_discovery |
| ProductDiscoveryService called in production | YES | generation_stage.py |
| product_discovery route registered | YES | main.py include_router |
| object_id linkage | YES | recommendations include object_id and bbox/mask |

## Verdict

**RoomAI now has a coherent generation + design intelligence + product discovery integration path.**

- Generation/editing pipeline: COHERENT
- Design intelligence pipeline: COHERENT
- Product discovery pipeline: CONNECTED TO GENERATION METADATA
- Marketplace connector implementations: STILL STUBS

Score: 78/100

## Remaining Gaps

- Ozon/WB/Yandex connectors still return empty product lists.
- Product Discovery Layer does not yet influence image generation prompts or editing operations.
- Product recommendations are attached to results, but UI/client consumption is not implemented.
- Product catalog ingestion and RPIL ranking remain separate from generation-stage product discovery.
