"""Validated, provider-neutral storyboard contract."""

import json


SCENE_FIELDS = {
    "title": 90, "visual_prompt": 1200, "camera": 140, "subject": 140,
    "environment": 140, "lighting": 140, "continuity": 140, "negative_prompt": 500,
}


def fallback(instruction, count):
    instructions = (
        ("Establish the scene", "Wide establishing shot", "Introduce the main subject, setting and visual palette."),
        ("Develop the action", "Slow tracking shot", "Show the subject carrying out the central action in the same setting."),
        ("Close the sequence", "Hold on a final composition", "Resolve the visible action and hold the final frame."),
    )
    return [
        {"title": title, "camera": camera, "visual_prompt": f"{direction} {instruction}"[:1200]}
        for title, camera, direction in instructions[:count]
    ]


def schema(count, durations):
    properties = {name: {"type": "string", "maxLength": limit, "minLength": int(name in ("title", "visual_prompt"))}
                  for name, limit in SCENE_FIELDS.items()}
    properties.update({
        "number": {"type": "integer", "minimum": 1, "maximum": count},
        "duration_seconds": {"type": "number", "enum": durations},
        "reference_strategy": {"type": "string", "enum": ["none", "previous_frame", "upload"]},
    })
    return {"type": "object", "additionalProperties": False, "required": ["scenes"], "properties": {
        "scenes": {"type": "array", "minItems": count, "maxItems": count, "items": {
            "type": "object", "required": list(properties), "additionalProperties": False,
            "properties": properties,
        }},
    }}


def validate(plan, count, durations):
    if not isinstance(plan, dict) or set(plan) != {"scenes"}:
        raise ValueError("The storyboard must contain one scenes array.")
    scenes = plan["scenes"]
    if not isinstance(scenes, list) or len(scenes) != count:
        raise ValueError(f"The storyboard must contain exactly {count} scenes.")
    fields = schema(count, durations)["properties"]["scenes"]["items"]["properties"]
    for number, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict) or set(scene) != set(fields):
            raise ValueError(f"Scene {number} does not match the storyboard format.")
        if type(scene["number"]) is not int or scene["number"] != number:
            raise ValueError("Storyboard scene numbers must follow scene order.")
        for name, limit in SCENE_FIELDS.items():
            value = scene[name]
            if not isinstance(value, str) or len(value) > limit or (name in ("title", "visual_prompt") and not value.strip()):
                raise ValueError(f"Scene {number} has an invalid {name.replace('_', ' ')}.")
        if type(scene["duration_seconds"]) not in (int, float) or scene["duration_seconds"] not in durations:
            raise ValueError(f"Scene {number} uses an unavailable duration.")
        strategy = scene["reference_strategy"]
        if strategy not in ("none", "previous_frame", "upload") or (number == 1 and strategy == "previous_frame"):
            raise ValueError(f"Scene {number} has an invalid reference strategy.")
    return plan


def plan_storyboard(invoke, instruction, count, durations):
    """The adapter receives only a storyboard request and its output schema."""
    if type(count) is not int or not 1 <= count <= 8:
        raise ValueError("Request one to eight storyboard scenes.")
    if not isinstance(instruction, str) or not 1 <= len(instruction.strip()) <= 2000:
        raise ValueError("Enter a story idea between 1 and 2000 characters.")
    output_schema = schema(count, durations)
    system = (
        "Plan a silent video as consecutive shots. Describe visible action and preserve the same subject, clothing, "
        "objects, palette, time, lighting and screen direction unless the story changes them. Write prompts "
        "that make sense independently. Use none for the first reference_strategy and previous_frame for later "
        "shots that share continuity. Return only one JSON object matching the supplied schema."
    )
    for attempt in range(2):
        response = invoke(system, instruction, output_schema)
        try:
            if not isinstance(response, str) or len(response) > 32768:
                raise ValueError("Storyboard output is too large.")
            return validate(json.loads(response), count, durations)
        except (ValueError, TypeError):
            if attempt == 0:
                system += " The previous response failed validation. Follow the exact fields and numbering."
    raise ValueError("The model did not return a valid storyboard. Try fewer scenes or edit the storyboard manually.")
