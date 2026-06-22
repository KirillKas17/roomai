from typing import Optional, Any
from core.router.renderers.base import BaseProviderRenderer
from core.router.delta_engine import SceneDelta, DeltaOperation

class LegacyRenderer(BaseProviderRenderer):
    def render(self, delta: SceneDelta) -> str:
        intent = delta.quality_level
        # Check operations
        if any(obj.operation == DeltaOperation.REMOVE for obj in delta.object_deltas):
            intent = "remove_object"
        elif any(obj.operation in (DeltaOperation.REPLACE, DeltaOperation.RESTYLE, DeltaOperation.ADD) for obj in delta.object_deltas):
            intent = "replace_object"
        elif any(obj.operation == DeltaOperation.RECOLOR for obj in delta.object_deltas):
            intent = "recolor"
        else:
            intent = "full_redesign"
                
        room_type_val = delta.room_type
        room = room_type_val.replace('_', ' ')
        
        # 1. REMOVE_OBJECT
        if intent == "remove_object":
            return "empty space, matching background, seamless inpainting, clean floor, clean wall, original lighting"
            
        # 2. SURFACE_EDIT / LOCAL_EDIT
        is_localized = intent in ("replace_object", "recolor", "furniture_upgrade")
        
        # Determine target object from delta
        target_obj = None
        target_color = None
        target_material = None
        for obj in delta.object_deltas:
            if obj.operation in (DeltaOperation.REPLACE, DeltaOperation.RECOLOR, DeltaOperation.RESTYLE, DeltaOperation.REMOVE, DeltaOperation.ADD):
                target_obj = obj.object_type
                target_color = obj.to_color
                target_material = obj.to_material.name if obj.to_material else None
                break
                
        obj_name = target_obj or "object"
        style = delta.target_style
        design_goal = f"A beautiful {style} {room}"
        
        constraints = delta.constraints
        def get_constraint(name: str) -> bool:
            if isinstance(constraints, dict):
                return constraints.get(name, True)
            if hasattr(constraints, name):
                return getattr(constraints, name)
            return True

        if is_localized:
            from core.router.prompt_composer import PromptComposer
            obj_enhanced = PromptComposer.enhance_word(obj_name, style)
            
            if intent == "recolor":
                color_hint = target_color or design_goal or "harmonious colors"
                intent_segment = f"{obj_enhanced} with {color_hint}, recolored surface"
            else:
                intent_segment = f"a beautiful modern {obj_enhanced}"
                if target_material:
                    intent_segment = f"{intent_segment}, {target_material}"
                elif design_goal:
                    intent_segment = f"{intent_segment}, {design_goal}"
                    
            from core.router.presets import get_preset
            preset = get_preset(style)
            material_palette = preset.material_palette if preset and hasattr(preset, "material_palette") else "high quality materials"
            material_hint = f"matching {material_palette}"
            
            layers = [
                intent_segment,
                f"{style} style" if style else "",
                material_hint,
                "seamless blend, natural lighting, perfect edges, photorealistic finish"
            ]
            cleaned_layers = [layer.strip() for layer in layers if layer and layer.strip()]
            return ", ".join(cleaned_layers)
            
        # 3. GLOBAL_REDESIGN
        intent_segment = f"complete {room} redesign"
        if design_goal:
            cleaned_goal = design_goal
            if cleaned_goal.lower().strip() == room.lower().strip():
                intent_segment = f"complete {room} redesign"
            else:
                intent_segment = f"complete {room} redesign, {cleaned_goal}"
            
        style_segment = f"{style.replace('_', ' ').title()} interior style"
        
        materials = delta.materials
        mat_names = []
        if isinstance(materials, list):
            for m in materials:
                if isinstance(m, dict):
                    m_name = m.get("name", "")
                else:
                    m_name = m.name if hasattr(m, "name") else ""
                if m_name:
                    mat_names.append(m_name)
        material_segment = f"finishes with {', '.join(mat_names)}" if mat_names else "high quality materials"
        
        lighting = delta.lighting
        if isinstance(lighting, dict):
            lighting_segment = lighting.get("profile_name", "diffused_daylight")
        else:
            lighting_segment = lighting.profile_name if hasattr(lighting, "profile_name") else "diffused_daylight"
        
        composition_sentence = "clean lines, open airy space, clutter-free layout"
        object_constraints = f"maintain clean lines of the {room}"
        
        preservation_segment = ""
        if get_constraint("preserve_room_scale") or get_constraint("preserve_wall_alignment"):
            preservation_segment = "preserve room layout, maintain door and window positions, architectural structure"
            
        quality_level = delta.quality_level
        quality_segment = ""
        if quality_level in ("premium", "luxury") or (design_goal and "premium" in design_goal.lower()):
            quality_segment = "architectural digest photography, high-end apartment design, ultra-realistic textures, 8k resolution"
            
        layers = [
            intent_segment,
            style_segment,
            material_segment,
            lighting_segment,
            composition_sentence,
            object_constraints,
            preservation_segment,
            quality_segment
        ]
        
        cleaned_layers = [layer.strip() for layer in layers if layer and layer.strip()]
        return ", ".join(cleaned_layers)
