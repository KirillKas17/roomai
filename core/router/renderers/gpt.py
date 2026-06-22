from typing import Optional, Any
from core.router.renderers.base import BaseProviderRenderer
from core.router.delta_engine import SceneDelta, DeltaOperation

class GPTImageRenderer(BaseProviderRenderer):
    def render(self, delta: SceneDelta) -> str:
        style_title = delta.target_style.title().replace('_', ' ')
        
        # Resolve properties from delta
        room_type_val = delta.room_type
        room_title = room_type_val.replace("_", " ")
        
        design_goal = f"A beautiful {style_title} {room_title}"
        
        constraints = delta.constraints
        def get_constraint(name: str) -> bool:
            if isinstance(constraints, dict):
                return constraints.get(name, True)
            if hasattr(constraints, name):
                return getattr(constraints, name)
            return True

        paragraphs = []
        paragraphs.append(f"Generate a photo of a {style_title} style {room_title}. The design goal is: {design_goal}.")
        
        # Spatial geometry
        geo = []
        if get_constraint("preserve_room_scale"):
            geo.append("Keep the original room layout and floor plan exactly as they are.")
        if get_constraint("preserve_wall_alignment"):
            geo.append("Ensure the walls and ceiling structure are maintained.")
        if geo:
            paragraphs.append(" ".join(geo))
            
        # Delta operations description
        delta_descs = []
        for obj in delta.object_deltas:
            op = obj.operation
            name = obj.object_type.replace('_', ' ')
            
            if op == DeltaOperation.REMOVE:
                delta_descs.append(f"Remove the existing {name} completely, filling the space with matching background.")
            elif op == DeltaOperation.RECOLOR:
                from_c = obj.from_color or "original color"
                to_c = obj.to_color or "new color"
                delta_descs.append(f"Modify the existing {name}: change its color from {from_c} to {to_c}.")
            elif op == DeltaOperation.RESTYLE:
                from_m = obj.from_material.name if obj.from_material else "original material"
                to_m = obj.to_material.name if obj.to_material else "new material"
                delta_descs.append(f"Modify the existing {name}: change its material/texture from {from_m} to {to_m}.")
            elif op == DeltaOperation.REPLACE:
                to_m = f"{obj.to_material.name} " if obj.to_material else ""
                delta_descs.append(f"Replace the original {name} with a new {to_m}{name} in the exact same position.")
            elif op == DeltaOperation.ADD:
                to_m = f"{obj.to_material.name} " if obj.to_material else ""
                color_str = f"{obj.to_color} " if obj.to_color else ""
                delta_descs.append(f"Add a new {color_str}{to_m}{name} to the room layout.")
            elif op == DeltaOperation.MOVE:
                delta_descs.append(f"Move the existing {name} to a new position.")
            elif op == DeltaOperation.ROTATE:
                delta_descs.append(f"Rotate the existing {name} around its axis.")
            elif op == DeltaOperation.RELIGHT:
                delta_descs.append(f"Adjust the lighting on the {name}.")
                
        if delta_descs:
            paragraphs.append(" ".join(delta_descs))
            
        # Materials and architecture
        arch = []
        architecture = delta.architecture
        if isinstance(architecture, dict):
            for key, val in architecture.items():
                arch.append(f"The {key} features {val}.")
            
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
                
                finish = f" with a {m_finish} finish" if m_finish else ""
                app = f" on the {m_app}" if m_app else ""
                arch.append(f"We see {m_name}{finish}{app}.")
            
        if arch:
            paragraphs.append(" ".join(arch))
            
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
        
        light_desc = f"The scene has {light_mood} lighting, primarily sourced from a {light_primary or 'window'}. The lighting color temperature is warm and cozy at {light_temp}K."
        paragraphs.append(light_desc)
        
        # Camera
        camera = delta.camera
        if isinstance(camera, dict):
            cam_lens = camera.get("lens", "35mm")
            cam_persp = camera.get("perspective", "eye_level")
        else:
            cam_lens = camera.lens if hasattr(camera, "lens") else "35mm"
            cam_persp = camera.perspective if hasattr(camera, "perspective") else "eye_level"
        
        camera_desc = f"The image should look like a professional photograph shot from an {cam_persp.replace('_', ' ')} view using a {cam_lens} to capture a balanced composition."
        paragraphs.append(camera_desc)
        
        return "\n\n".join(paragraphs)
