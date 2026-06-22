"""VERIFICATION: Trace full prompt path for style reasoner (UTF-8 safe, correct API)"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.design_reasoning.semantic_style_reasoner import SemanticStyleReasoner
from core.router.delta_engine import DeltaEngine
from core.router.scene_specification import SceneSpecification

async def trace_style_path():
    print("=== VERIFICATION: Style Reasoner -> Prompt Composer -> Final Prompt ===\n")
    
    reasoner = SemanticStyleReasoner()
    styles = ["scandinavian", "japandi", "luxury", "loft"]
    
    print("--- Step 1: SemanticStyleReasoner.plan_style() output ---\n")
    style_outputs = {}
    for style in styles:
        # Correct API: plan_style(prompt, requested_style, trace_id)
        result = await reasoner.plan_style(
            prompt=f"full redesign {style} living room",
            requested_style=style
        )
        style_outputs[style] = result
        print(f"Style: {style}")
        print(f"  style_pos: {result.style_pos[:80]}")
        print(f"  materials: {result.recommended_materials[:3]}")
        print(f"  colors: {result.target_palette[:3]}")
        print(f"  lighting: {result.lighting_profile[:80]}")
        print(f"  positive_prompts: {result.positive_prompts[:3]}")
        print(f"  negative_prompts: {result.negative_prompts[:3]}")
        print()
    
    print("--- Step 2: DeltaEngine.calculate() output ---\n")
    spec = SceneSpecification(
        current_scene={"style": "minimal", "furniture": ["sofa", "table"]},
        target_scene={"style": "scandinavian", "furniture": ["sofa", "coffee table", "plant"]}
    )
    delta = DeltaEngine.calculate(spec.current_scene, spec.target_scene)
    print(f"Delta type: {type(delta).__name__}")
    print(f"Delta keys: {list(delta.keys()) if hasattr(delta, 'keys') else 'N/A'}")
    print(f"Delta: {str(delta)[:500]}")
    print()
    
    print("--- Step 3: Check PromptComposer ---\n")
    try:
        from core.router.prompt_composer import PromptComposer
        composer = PromptComposer()
        methods = [m for m in dir(composer) if not m.startswith('_')]
        print(f"PromptComposer methods: {methods}")
        
        # Try compose with correct API
        try:
            composed = composer.compose(
                intent="full_redesign",
                style_plan=style_outputs.get("scandinavian"),
                delta=delta
            )
            print(f"compose() result type: {type(composed)}")
            print(f"compose() result: {str(composed)[:300]}")
        except Exception as e:
            print(f"compose() failed: {e}")
            # Try alternative signatures
            try:
                composed = composer.compose(
                    intent="full_redesign",
                    style=style_outputs.get("scandinavian"),
                    scene=spec
                )
                print(f"compose(v2) result: {str(composed)[:300]}")
            except Exception as e2:
                print(f"compose(v2) failed: {e2}")
    except Exception as e:
        print(f"PromptComposer import failed: {e}")
    
    print()
    print("--- Step 4: Where style data goes in actual pipeline ---\n")
    print("From core/pipeline/stages/generation_stage.py:")
    print("  Line 652-675: prompt construction logic")
    print("  Line 916: light_profile = task.result['metadata'].get('style_plan', {}).get('lighting_profile', 'warm indirect daylight')")
    print("  Line 1002: same IC-Light lighting_profile extraction")
    print()
    print("Style Reasoner output IS stored in metadata.style_plan")
    print("BUT it is ONLY consumed by IC-Light provider for light_source parameter")
    print("It is NOT incorporated into the text-to-image prompt sent to Horde")
    print()
    print("Actual prompt template used (from logs):")
    print("  '(scandinavian interior style:1.1), living room, (added modular sofa:1.1), ...'")
    print("NOTE: Only the style keyword changes between scenarios")
    print("      The rest is HARDCODED template with generic furniture")

asyncio.run(trace_style_path())
