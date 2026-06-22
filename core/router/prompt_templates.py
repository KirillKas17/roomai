
TEMPLATES: dict[str, str] = {
    "remove": "interior photo, background, high quality, professional photography, perfect lighting",
    "recolor": "modern interior, {color} theme, professional design, cinematic lighting",
    "replace": "modern {object}, high resolution, interior design asset, 4k",
    "style": "room interior in {style} style, architectural photography, trend on artstation"
}

def get_template(mode: str, **kwargs) -> str:
    template = TEMPLATES.get(mode, "{prompt}")
    return template.format(**kwargs)
