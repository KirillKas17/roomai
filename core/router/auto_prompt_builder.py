
class AutoPromptBuilder:
    STYLE_MAP = {
        "scandinavian": "Scandinavian style, clean lines, natural wood, light colors, functional, cozy atmosphere, hygge",
        "modern": "modern interior, sleek design, contemporary furniture, high-end finish, minimalist aesthetics",
        "luxury": "luxury interior, premium materials, elegant decor, expensive look, marble and gold accents",
        "minimal": "minimalist interior, simple forms, decluttered space, neutral palette, calm atmosphere",
        "loft": "loft style, industrial design, exposed brick, metal accents, open space, urban feeling",
        "japandi": "Japandi style, Japanese minimalism meets Scandinavian functionality, natural materials, Zen atmosphere"
    }

    ROOM_HINTS = {
        "living_room": "spacious living room",
        "bedroom": "cozy bedroom",
        "kitchen": "functional kitchen",
        "bathroom": "clean bathroom",
        "dining_room": "elegant dining room",
        "office": "productive home office",
    }

    @staticmethod
    def build(
        intent: str,
        style: str | None = None,
        object_type: str | None = None,
        original_prompt: str = "",
        room_type: str | None = None,
    ) -> str:
        intent = intent.lower()
        style_desc = AutoPromptBuilder.STYLE_MAP.get(style.lower() if style else "", "")
        
        if not style_desc and style:
            style_desc = f"{style} style"

        if intent == "remove_object":
            return "empty space, matching background, seamless inpainting, clean floor, clean wall"
            
        if intent == "replace_object" and object_type:
            prompt = f"modern {object_type}"
            if style_desc:
                prompt += f", {style_desc}"
            prompt += ", highly detailed, realistic, high quality"
            return prompt
            
        if intent == "full_redesign":
            room_hint = AutoPromptBuilder.ROOM_HINTS.get(room_type or "", "interior space")
            prompt = f"complete {room_hint} redesign"
            if style_desc:
                prompt += f" in {style_desc}"
            prompt += ", professional interior photography, 8k, unreal engine 5 render, perfect lighting"
            return prompt
            
        if intent == "change_style":
            return f"redesign room in {style_desc}, maintain structure, high quality"

        # If user provided a prompt, we enhance it with style
        final_prompt = original_prompt
        if style_desc and style_desc.lower() not in final_prompt.lower():
            final_prompt = f"{final_prompt}, {style_desc}"
            
        return final_prompt
