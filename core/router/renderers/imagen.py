from typing import Optional, Any
from core.router.renderers.base import BaseProviderRenderer
from core.router.delta_engine import SceneDelta, DeltaOperation

class ImagenRenderer(BaseProviderRenderer):
    def render(self, delta: SceneDelta) -> str:
        camera = delta.camera
        if isinstance(camera, dict):
            cam_lens = camera.get("lens", "35mm")
            cam_shot = camera.get("shot_type", "wide_angle")
            cam_persp = camera.get("perspective", "eye_level")
        else:
            cam_lens = camera.lens if hasattr(camera, "lens") else "35mm"
            cam_shot = camera.shot_type if hasattr(camera, "shot_type") else "wide_angle"
            cam_persp = camera.perspective if hasattr(camera, "perspective") else "eye_level"
        
        style = delta.target_style
        
        room_type_val = delta.room_type
        room = room_type_val.replace("_", " ")
        
        constraints = delta.constraints
        def get_constraint(name: str) -> bool:
            if isinstance(constraints, dict):
                return constraints.get(name, True)
            if hasattr(constraints, name):
                return getattr(constraints, name)
            return True
        
        parts = []
        # Photo base
        parts.append(f"An architectural interior shot of a {style} style {room}.")
        parts.append(f"Shot with a {cam_lens} on a professional camera, {cam_shot} framing, {cam_persp.replace('_', ' ')} perspective.")
        
        # Geometry
        geo = []
        if get_constraint("preserve_room_scale"):
            geo.append("original room layout preserved")
        if get_constraint("preserve_wall_alignment"):
            geo.append("walls structure maintained")
        if geo:
            parts.append(f"Composition showing {', '.join(geo)}.")
            
        # Delta operations
        delta_parts = []
        for obj in delta.object_deltas:
            op = obj.operation
            name = obj.object_type.replace('_', ' ')
            
            if op == DeltaOperation.REMOVE:
                delta_parts.append(f"removed {name}")
            elif op == DeltaOperation.RECOLOR:
                delta_parts.append(f"recolored {name} to {obj.to_color or 'new color'}")
            elif op == DeltaOperation.RESTYLE:
                delta_parts.append(f"restyled {name} with {obj.to_material.name if obj.to_material else 'new material'}")
            elif op == DeltaOperation.REPLACE:
                delta_parts.append(f"replaced {name} with new version")
            elif op == DeltaOperation.ADD:
                color_str = f"{obj.to_color} " if obj.to_color else ""
                mat_name = obj.to_material.name if obj.to_material else ""
                delta_parts.append(f"added {color_str}{mat_name} {name}")
            elif op in (DeltaOperation.MOVE, DeltaOperation.ROTATE):
                delta_parts.append(f"repositioned {name}")
                
        if delta_parts:
            parts.append(f"Modifications in scene: {', '.join(delta_parts)}.")
            
        # Materials / architecture
        mats = []
        architecture = delta.architecture
        if isinstance(architecture, dict):
            for key, val in architecture.items():
                mats.append(f"{val} {key}")
            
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
                
                finish = f" {m_finish}" if m_finish else ""
                app = f" on the {m_app}" if m_app else ""
                mats.append(f"{m_name}{finish}{app}")
            
        if mats:
            parts.append(f"Materials include {', '.join(mats)}.")
            
        # Lighting
        lighting = delta.lighting
        if isinstance(lighting, dict):
            light_mood = lighting.get("mood", "airy")
            light_primary = lighting.get("primary_source")
            light_temp = lighting.get("temperature_kelvin", 3200)
        else:
            light_mood = lighting.mood if hasattr(lighting, "mood") else "airy"
            light_primary = lighting.primary_source if hasattr(lighting, "primary_source") else None
            light_temp = lighting.temperature_kelvin if hasattr(lighting, "temperature_kelvin") else 3200
        
        parts.append(f"Lighting profile is {light_mood} from {light_primary or 'natural source'}, temperature {light_temp}K, soft ambient shadows.")
        
        return " ".join(parts)
