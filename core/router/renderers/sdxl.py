from typing import Optional, Any
from core.router.renderers.base import BaseProviderRenderer
from core.router.delta_engine import SceneDelta, DeltaOperation

class SDXLRenderer(BaseProviderRenderer):
    def render(self, delta: SceneDelta) -> str:
        # Resolve properties from delta
        room_type_val = delta.room_type
        
        constraints = delta.constraints
        def get_constraint(name: str) -> bool:
            if isinstance(constraints, dict):
                return constraints.get(name, True)
            if hasattr(constraints, name):
                return getattr(constraints, name)
            return True

        tags = []
        tags.append(f"({delta.target_style.replace('_', ' ')} interior style:1.1)")
        tags.append(f"{room_type_val.replace('_', ' ')}")
        
        # Translate SceneDelta operations to tag modifiers
        for obj in delta.object_deltas:
            op = obj.operation
            name = obj.object_type.replace('_', ' ')
            
            if op == DeltaOperation.REMOVE:
                tags.append(f"(removing {name}:1.2), empty background")
            elif op == DeltaOperation.RECOLOR:
                tags.append(f"(recolored {obj.to_color or 'new color'} {name}:1.2)")
            elif op == DeltaOperation.RESTYLE:
                to_m = obj.to_material.name if obj.to_material else "new material"
                tags.append(f"({to_m} {name}:1.2)")
            elif op == DeltaOperation.REPLACE:
                to_m = f"{obj.to_material.name} " if obj.to_material else ""
                tags.append(f"(replaced with {to_m}{name}:1.2)")
            elif op == DeltaOperation.ADD:
                to_m = f"{obj.to_material.name} " if obj.to_material else ""
                color_str = f"{obj.to_color} " if obj.to_color else ""
                tags.append(f"(added {color_str}{to_m}{name}:1.1)")
            elif op in (DeltaOperation.MOVE, DeltaOperation.ROTATE):
                tags.append(f"(moved {name}:1.1)")
                
        # Architecture
        architecture = delta.architecture
        if isinstance(architecture, dict):
            for key, val in architecture.items():
                tags.append(f"{val} {key}")
            
        # Materials
        materials = delta.materials
        if isinstance(materials, list):
            for mat in materials:
                if isinstance(mat, dict):
                    m_name = mat.get("name", "")
                    m_finish = mat.get("finish")
                else:
                    m_name = mat.name if hasattr(mat, "name") else ""
                    m_finish = mat.finish if hasattr(mat, "finish") else None
                finish_str = f", {m_finish}" if m_finish else ""
                tags.append(f"({m_name}{finish_str}:1.1)")
            
        # Lighting
        lighting = delta.lighting
        if isinstance(lighting, dict):
            light_profile = lighting.get("profile_name", "diffused_daylight")
            light_mood = lighting.get("mood", "airy")
        else:
            light_profile = lighting.profile_name if hasattr(lighting, "profile_name") else "diffused_daylight"
            light_mood = lighting.mood if hasattr(lighting, "mood") else "airy"
        
        tags.append(f"{light_profile}")
        tags.append(f"({light_mood} lighting:1.0)")
        
        # Geometry
        geo = []
        if get_constraint("preserve_room_scale"):
            geo.append("preserve room layout")
        if get_constraint("preserve_wall_alignment"):
            geo.append("architectural structure")
        if get_constraint("preserve_ceiling"):
            geo.append("preserve ceiling structure")
            
        tags.extend(geo)
        
        # Quality
        quality_level = delta.quality_level
        if quality_level in ("premium", "luxury"):
            tags.append("architectural digest photography")
            tags.append("ultra-realistic textures")
            tags.append("8k resolution")
            
        # Camera
        camera = delta.camera
        if isinstance(camera, dict):
            cam_shot = camera.get("shot_type", "wide_angle")
            cam_lens = camera.get("lens", "35mm")
        else:
            cam_shot = camera.shot_type if hasattr(camera, "shot_type") else "wide_angle"
            cam_lens = camera.lens if hasattr(camera, "lens") else "35mm"
        
        tags.append(f"{cam_shot}")
        tags.append(f"{cam_lens}")
        
        return ", ".join([t for t in tags if t])
