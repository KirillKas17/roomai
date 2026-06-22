from typing import Optional
from core.router.scene_specification import CurrentScene, TargetScene, SceneObject
from core.router.commands import deserialize_command
from core.router.room_program import get_room_program, RoomProgramResolver

class SceneProjectionEngine:
    @staticmethod
    def project(
        current_scene: CurrentScene, 
        commands_list: list[dict], 
        active_index: int,
        cached_scene: Optional[TargetScene] = None,
        cached_index: Optional[int] = None
    ) -> TargetScene:
        # Если передан валидный кэш
        if cached_scene is not None and cached_index is not None:
            # 1. Если индекс запроса в точности равен индексу кэша, возвращаем кэш
            if active_index == cached_index:
                return cached_scene
            
            # 2. Если индекс запроса ровно на 1 больше индекса кэша (последовательный шаг вперед)
            if active_index == cached_index + 1 and active_index < len(commands_list):
                import copy
                scene = copy.deepcopy(cached_scene)
                cmd_dict = commands_list[active_index]
                cmd = deserialize_command(cmd_dict)
                scene = cmd.execute(scene)
                return scene

        # baseline initialization
        from core.router.scene_specification import RoomType
        try:
            r_type = RoomType(current_scene.room_type)
        except ValueError:
            r_type = RoomType.LIVING_ROOM
            
        program = get_room_program(r_type)
        scene = RoomProgramResolver.resolve(current_scene, program)
        scene.style = "warm_modern"
        scene.architecture = current_scene.architecture.copy()
        scene.materials = current_scene.materials.copy()
        
        # Sequentially apply active commands from Command Log
        if active_index >= 0 and active_index < len(commands_list):
            for i in range(active_index + 1):
                cmd_dict = commands_list[i]
                cmd = deserialize_command(cmd_dict)
                scene = cmd.execute(scene)
                
        return scene
