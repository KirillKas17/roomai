import uuid
from typing import List, Dict
from pydantic import BaseModel, Field
from core.router.scene_specification import RoomType, CurrentScene, TargetScene, SceneObject

class RoomProgram(BaseModel):
    room_type: RoomType
    required_furniture: List[str] = Field(default_factory=list)
    default_decor: List[str] = Field(default_factory=list)
    architecture_defaults: Dict[str, str] = Field(default_factory=dict)

ROOM_PROGRAMS: Dict[RoomType, RoomProgram] = {
    RoomType.BEDROOM: RoomProgram(
        room_type=RoomType.BEDROOM,
        required_furniture=["king-size bed frame", "bedside tables", "wardrobe"],
        default_decor=["area rug under the bed", "bedside lamps", "linen curtains"],
        architecture_defaults={"walls": "matte plaster", "floor": "hardwood planks", "ceiling": "flat white plaster"}
    ),
    RoomType.KIDS_BEDROOM: RoomProgram(
        room_type=RoomType.KIDS_BEDROOM,
        required_furniture=["single child bed with guardrails", "toy storage cubby", "study desk and ergonomic chair"],
        default_decor=["soft play rug", "whimsical wall art", "colorful storage baskets"],
        architecture_defaults={"walls": "washable eco-paint", "floor": "natural cork flooring", "ceiling": "flat white plaster"}
    ),
    RoomType.LIVING_ROOM: RoomProgram(
        room_type=RoomType.LIVING_ROOM,
        required_furniture=["modular sofa", "coffee table", "media console table"],
        default_decor=["large floor rug", "minimalist floor lamp", "statement indoor plant"],
        architecture_defaults={"walls": "accent wall finish", "floor": "wide-plank wood flooring", "ceiling": "flat white plaster"}
    ),
    RoomType.DINING_ROOM: RoomProgram(
        room_type=RoomType.DINING_ROOM,
        required_furniture=["dining table", "dining chairs", "sideboard credenza"],
        default_decor=["pendant light centered over table", "tabletop ceramic centerpiece"],
        architecture_defaults={"walls": "warm paint", "floor": "timber flooring", "ceiling": "flat white plaster"}
    ),
    RoomType.KITCHEN: RoomProgram(
        room_type=RoomType.KITCHEN,
        required_furniture=["kitchen counter cabinetry", "kitchen island", "bar stools"],
        default_decor=["under-cabinet LED profiles", "minimalist kitchen utensil organizer"],
        architecture_defaults={"walls": "ceramic tile backsplash", "floor": "large-format porcelain tiles", "ceiling": "flat white plaster"}
    ),
    RoomType.OFFICE: RoomProgram(
        room_type=RoomType.OFFICE,
        required_furniture=["executive writing desk", "ergonomic office task chair", "bookshelf unit"],
        default_decor=["desk organizer", "architectural desk lamp", "framed certificate prints"],
        architecture_defaults={"walls": "sound-absorbing paint", "floor": "low-pile carpet", "ceiling": "flat white plaster"}
    ),
    RoomType.BATHROOM: RoomProgram(
        room_type=RoomType.BATHROOM,
        required_furniture=["sink vanity cabinet", "shower enclosure", "mirrored cabinet"],
        default_decor=["plush bath mats", "matching soap dispenser set"],
        architecture_defaults={"walls": "waterproof ceramic tiles", "floor": "non-slip porcelain tiles", "ceiling": "flat white plaster"}
    )
}

def get_room_program(room_type: str | RoomType) -> RoomProgram:
    try:
        r_type = RoomType(room_type) if isinstance(room_type, str) else room_type
    except ValueError:
        r_type = RoomType.LIVING_ROOM
    return ROOM_PROGRAMS.get(r_type, ROOM_PROGRAMS[RoomType.LIVING_ROOM])

class RoomProgramResolver:
    @staticmethod
    def resolve(current_scene: CurrentScene, program: RoomProgram) -> TargetScene:
        # Extract types of already existing objects to prevent duplication
        existing_types = {obj.object_type.lower().strip() for obj in current_scene.objects}
        
        target_objects = []
        
        # Existing objects are preserved (action_required = 'keep')
        for obj in current_scene.objects:
            obj_copy = obj.model_copy()
            obj_copy.action_required = "keep"
            target_objects.append(obj_copy)
            
        # Add missing items from RoomProgram required_furniture without duplication
        for req_item in program.required_furniture:
            req_item_norm = req_item.lower().strip()
            
            # Simple check if similar object type is already in room
            is_duplicate = False
            for ext in existing_types:
                if ext in req_item_norm or req_item_norm in ext:
                    is_duplicate = True
                    break
                    
            if not is_duplicate:
                new_id = f"add_{req_item_norm.replace(' ', '_')}_{str(uuid.uuid4())[:8]}"
                target_objects.append(
                    SceneObject(
                        id=new_id,
                        object_type=req_item,
                        action_required="add"
                    )
                )
                
        return TargetScene(
            style="warm_modern",  # Temporary placeholder, replaced by actual style in Builder
            room_type=current_scene.room_type,
            architecture=current_scene.architecture.copy(),
            materials=current_scene.materials.copy(),
            objects=target_objects
        )
