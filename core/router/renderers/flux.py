from typing import Optional, Any
from core.router.renderers.base import BaseProviderRenderer
from core.router.delta_engine import SceneDelta, DeltaOperation

class FluxRenderer(BaseProviderRenderer):
    def render(self, delta: SceneDelta) -> str:
        style_title = delta.target_style.title().replace('_', ' ')
        
        # Resolve properties from delta
        room_type_val = delta.room_type
        room_title = room_type_val.replace("_", " ")
        
        constraints = delta.constraints
        def get_constraint(name: str) -> bool:
            if isinstance(constraints, dict):
                return constraints.get(name, True)
            if hasattr(constraints, name):
                return getattr(constraints, name)
            return True

        # 1. Introduction
        intro = f"A professional wide-angle interior photograph of a {style_title} style {room_title}."
        
        # 2. Geometry Constraints V2
        geo_parts = []
        if get_constraint("preserve_room_scale"):
            geo_parts.append("The original floor plan and room layout are strictly preserved")
        if get_constraint("preserve_wall_alignment"):
            geo_parts.append("maintaining the exact structure of walls")
        if get_constraint("preserve_ceiling"):
            geo_parts.append("ceiling structures remain static")
        if get_constraint("preserve_perspective_lines"):
            geo_parts.append("preserving the original camera perspective lines")
            
        geo_sentence = ""
        if geo_parts:
            geo_sentence = ", ".join(geo_parts) + "."
            geo_sentence = geo_sentence.replace("preserved, maintaining", "preserved while maintaining")
            
        # 3. Translate SceneDelta operations
        delta_sentences = []
        for obj in delta.object_deltas:
            op = obj.operation
            name = obj.object_type.replace('_', ' ')
            
            if op == DeltaOperation.REMOVE:
                delta_sentences.append(f"The original {name} has been removed, leaving clean empty space.")
            elif op == DeltaOperation.RECOLOR:
                from_c = obj.from_color or "original color"
                to_c = obj.to_color or "new color"
                delta_sentences.append(f"The existing {name} has been recolored from {from_c} to {to_c}.")
            elif op == DeltaOperation.RESTYLE:
                from_m = obj.from_material.name if obj.from_material else "original material"
                to_m = obj.to_material.name if obj.to_material else "new material"
                delta_sentences.append(f"The material of the {name} is restyled from {from_m} to {to_m}.")
            elif op == DeltaOperation.REPLACE:
                to_m = f"{obj.to_material.name} " if obj.to_material else ""
                delta_sentences.append(f"The original {name} is replaced with a new modern {to_m}{name}.")
            elif op == DeltaOperation.ADD:
                to_m = f"{obj.to_material.name} " if obj.to_material else ""
                color_str = f"{obj.to_color} " if obj.to_color else ""
                delta_sentences.append(f"A new {color_str}{to_m}{name} is added to the scene.")
            elif op == DeltaOperation.MOVE:
                delta_sentences.append(f"The existing {name} is moved to a new position.")
            elif op == DeltaOperation.ROTATE:
                delta_sentences.append(f"The existing {name} is rotated to face a different angle.")
            elif op == DeltaOperation.RELIGHT:
                delta_sentences.append(f"The light source on the {name} is adjusted.")
                
        delta_sentence = " ".join(delta_sentences)
        
        # 4. Architecture and materials
        arch_details = []
        architecture = delta.architecture
        if isinstance(architecture, dict):
            for key, val in architecture.items():
                arch_details.append(f"{key} featuring {val}")
            
        materials = delta.materials
        if isinstance(materials, list):
            for mat in materials:
                if isinstance(mat, dict):
                    m_name = mat.get("name", "")
                    m_finish = mat.get("finish")
                    m_app = mat.get("application")
                else:
                    m_name = mat.name if hasattr(mat, "name") else ""
                    m_finish = mat.finish if hasattr(mat, "finish") else None
                    m_app = mat.application if hasattr(mat, "application") else None
                
                finish_str = f" {m_finish}" if m_finish else ""
                app_str = f" for the {m_app}" if m_app else ""
                arch_details.append(f"{m_name}{finish_str}{app_str}")
            
        arch_sentence = ""
        if arch_details:
            arch_sentence = f"The design showcases {', '.join(arch_details)}."
            
        # 5. Lighting
        lighting = delta.lighting
        if isinstance(lighting, dict):
            light_mood = lighting.get("mood", "airy")
            light_primary = lighting.get("primary_source")
            light_temp = lighting.get("temperature_kelvin", 3200)
        else:
            light_mood = lighting.mood if hasattr(lighting, "mood") else "airy"
            light_primary = lighting.primary_source if hasattr(lighting, "primary_source") else None
            light_temp = lighting.temperature_kelvin if hasattr(lighting, "temperature_kelvin") else 3200
        
        light_sentence = f"The space is illuminated by {light_mood} lighting from a {light_primary or 'natural source'}, with a color temperature of {light_temp}K."
        
        # 6. Camera
        camera = delta.camera
        if isinstance(camera, dict):
            cam_lens = camera.get("lens", "35mm")
            cam_persp = camera.get("perspective", "eye_level")
        else:
            cam_lens = camera.lens if hasattr(camera, "lens") else "35mm"
            cam_persp = camera.perspective if hasattr(camera, "perspective") else "eye_level"
        
        camera_sentence = f"Shot with a {cam_lens} lens from an {cam_persp.replace('_', ' ')} perspective."
        
        # Assemble
        sentences = [intro, geo_sentence, delta_sentence, arch_sentence, light_sentence, camera_sentence]
        return " ".join([s for s in sentences if s])
