import uuid
from core.router.scene_specification import (
    SceneSpecification, SceneType, RoomType, SceneObject, 
    CurrentScene, TargetScene, MaterialElement, LightingConfiguration, 
    CameraConfiguration, GeometryConstraintsV2
)
from core.router.style_profile import get_style_profile
from core.router.room_program import get_room_program, RoomProgramResolver

class SceneSpecificationBuilder:
    @staticmethod
    def build_from_request(
        intent: str,
        style_name: str | None,
        custom_prompt: str | None,
        room_type_str: str | None,
        object_type: str | None,
        scene_graph: dict | None = None,
        material_analysis: dict | None = None,
        style_plan: dict | None = None
    ) -> SceneSpecification:
        # Determine intent / scene_type
        intent_val = intent.lower().strip() if intent else "full_redesign"
        if intent_val == "recolor_object":
            intent_val = "recolor"
            
        try:
            scene_type = SceneType(intent_val)
        except ValueError:
            scene_type = SceneType.FULL_REDESIGN
            
        # Determine room_type
        room_norm = room_type_str.lower().strip() if room_type_str else "living_room"
        if "kids" in room_norm or "children" in room_norm:
            room_norm = "kids_bedroom"
            
        try:
            room_type = RoomType(room_norm)
        except ValueError:
            room_type = RoomType.LIVING_ROOM
            
        style = style_name or "warm_modern"
        profile = get_style_profile(style)
        program = get_room_program(room_type)
        
        # Build CurrentScene
        current_objects = []
        if scene_graph and "nodes" in scene_graph:
            for node in scene_graph.get("nodes", []):
                obj_id = node.get("id", str(uuid.uuid4()))
                obj_type = node.get("type", "object")
                current_objects.append(SceneObject(
                    id=obj_id,
                    object_type=obj_type,
                    color=node.get("color"),
                    material=MaterialElement(name=node.get("material")) if node.get("material") else None
                ))
        
        current = CurrentScene(
            room_type=room_type.value,
            floor_material=material_analysis.get("detected_materials", {}).get("floor") if material_analysis else None,
            walls=material_analysis.get("detected_materials", {}).get("walls") if material_analysis else None,
            objects=current_objects,
            camera=CameraConfiguration(
                shot_type="wide_angle",
                lens="35mm tilt-shift lens",
                perspective="eye_level"
            )
        )
        
        # Build TargetScene using RoomProgramResolver
        target = RoomProgramResolver.resolve(current, program)
        target.style = style
        
        # Explicit operations overrides (recolor, replace, remove)
        for obj in target.objects:
            if scene_type == SceneType.OBJECT_REMOVAL and obj.object_type == object_type:
                obj.action_required = "remove"
            elif scene_type in (SceneType.REPLACE_OBJECT, SceneType.FURNITURE_UPGRADE) and obj.object_type == object_type:
                obj.action_required = "replace"
                # If custom_prompt defines a specific color or material, apply it to target
                if custom_prompt:
                    obj.material = MaterialElement(name=custom_prompt)
            elif scene_type == SceneType.RECOLOR and obj.object_type == object_type:
                obj.action_required = "recolor"
                if custom_prompt:
                    obj.color = custom_prompt
        
        # Architecture Defaults
        arch = program.architecture_defaults.copy()
        
        # Materials mapping from style profile
        mats = profile.allowed_materials.copy()
        
        # Lighting config
        lighting = LightingConfiguration(
            profile_name=profile.lighting_rules[0] if profile.lighting_rules else "diffused_daylight",
            mood="airy" if style in ("scandinavian", "japandi") else "cozy",
            temperature_kelvin=3200 if style != "scandinavian" else 5500
        )
        
        # Decor config
        decor = program.default_decor.copy() + profile.decor_rules.copy()
        
        # Constraints
        constraints = GeometryConstraintsV2(
            preserve_ceiling=True,
            preserve_furniture_positions=True,
            preserve_perspective_lines=True,
            preserve_depth_relationships=True,
            preserve_room_scale=True,
            preserve_wall_alignment=True,
            preserve_floor_continuity=True
        )
        
        # Camera
        camera = CameraConfiguration(
            shot_type="wide_angle",
            lens="35mm tilt-shift lens",
            perspective="eye_level"
        )
        
        return SceneSpecification(
            scene_type=scene_type,
            room_type=room_type,
            style=style,
            design_goal=custom_prompt or f"A beautiful {style} {room_type.value}",
            architecture=arch,
            materials=mats,
            lighting=lighting,
            furniture=target.objects,
            decor=decor,
            constraints=constraints,
            camera=camera,
            current_scene=current,
            target_scene=target
        )
