LIGHTING_PRESETS = [
    {"name": "Golden Hour", "description": "Warm, soft, directional light", "prompt": "golden hour lighting, warm directional sunlight", "best_for": "Portraits, landscapes"},
    {"name": "Blue Hour", "description": "Cool, ethereal, twilight tones", "prompt": "blue hour lighting, cool ethereal twilight", "best_for": "Moody scenes"},
    {"name": "Softbox", "description": "Even, studio-quality illumination", "prompt": "softbox studio lighting, even illumination", "best_for": "Products, headshots"},
    {"name": "Rembrandt", "description": "Dramatic triangle highlight on face", "prompt": "Rembrandt lighting, dramatic facial triangle highlight", "best_for": "Character portraits"},
    {"name": "Rim Light", "description": "Glowing outline separating subject from background", "prompt": "rim lighting, glowing backlit outline", "best_for": "Dramatic, editorial"},
    {"name": "Diffused Natural", "description": "Soft, even light with no harsh shadows", "prompt": "diffused natural light, soft even illumination", "best_for": "Casual, lifestyle"},
    {"name": "Neon", "description": "Vibrant, colorful, urban light sources", "prompt": "neon lighting, vibrant colorful urban glow", "best_for": "Night scenes, cyberpunk"},
    {"name": "Chiaroscuro", "description": "Extreme contrast with dark backgrounds", "prompt": "chiaroscuro lighting, extreme contrast, dark background", "best_for": "Fine art, dramatic"}
]

CAMERA_PRESETS = [
    {"name": "Portrait 85mm f/1.4", "description": "Classic portrait with creamy bokeh", "prompt": "shot with 85mm f/1.4 lens, shallow depth of field, creamy bokeh"},
    {"name": "Environmental 35mm f/2.8", "description": "Wide context with slight blur", "prompt": "shot with 35mm f/2.8 lens, environmental portrait"},
    {"name": "Standard 50mm f/1.8", "description": "Natural perspective, slight background blur", "prompt": "shot with 50mm f/1.8 lens, natural perspective"},
    {"name": "Wide 24mm f/2.8", "description": "Wide angle for environments and architecture", "prompt": "shot with 24mm f/2.8 wide-angle lens"},
    {"name": "Macro 100mm", "description": "Extreme detail for close-up products", "prompt": "shot with 100mm macro lens, extreme detail, sharp focus"},
    {"name": "Tilt-Shift", "description": "Miniature effect or selective focus plane", "prompt": "tilt-shift lens, selective focus plane"},
    {"name": "Hasselblad Medium Format", "description": "Exceptional detail, medium-format look", "prompt": "shot on Hasselblad medium format, exceptional detail"},
    {"name": "Canon EOS R5", "description": "Professional full-frame DSLR characteristics", "prompt": "shot on Canon EOS R5, professional DSLR"},
    {"name": "Fujifilm X-T5", "description": "Slightly vintage, warm film simulation", "prompt": "shot on Fujifilm X-T5, film simulation, warm color grading"},
    {"name": "Sony A7IV", "description": "High dynamic range, cinematic tones", "prompt": "shot on Sony A7IV, high dynamic range"}
]

STYLE_PRESETS = [
    {"name": "Photorealistic", "prompt": "raw photo, detailed skin texture, skin pores, film grain, candid, unretouched", "negative": "cartoon, illustration, 3d render, anime, painting, blurry, distorted, plastic skin"},
    {"name": "Cinematic", "prompt": "cinematic lighting, anamorphic lens flare, color graded, film still, dramatic", "negative": "flat lighting, amateur, snapshot, overexposed"},
    {"name": "Editorial", "prompt": "Vogue magazine cover, editorial lighting, high fashion, contrasty, dramatic pose", "negative": "casual, amateur, low quality, blurry"},
    {"name": "Concept Art", "prompt": "concept art, matte painting, epic composition, dramatic sky, digital painting", "negative": "photo, realistic, mundane, simple"},
    {"name": "Anime", "prompt": "anime style, clean line art, cel-shaded, vibrant colors, detailed eyes", "negative": "photo, realistic, western, 3d render"},
    {"name": "Watercolor", "prompt": "watercolor painting, soft edges, paper texture, flowing pigments, artistic", "negative": "photo, digital, sharp edges, 3d render"}
]

SHOT_TYPES = [
    {"name": "Extreme Close-Up", "prompt": "extreme close-up shot"},
    {"name": "Close-Up", "prompt": "close-up shot"},
    {"name": "Medium Close-Up", "prompt": "medium close-up shot"},
    {"name": "Medium Shot", "prompt": "medium shot"},
    {"name": "Full Body", "prompt": "full body shot"},
    {"name": "Wide Establishing", "prompt": "wide establishing shot"}
]

MEDIUM_TYPES = [
    {"name": "Photograph", "prompt": "A photograph"},
    {"name": "Digital Painting", "prompt": "A digital painting"},
    {"name": "3D Render", "prompt": "A 3D render"},
    {"name": "Oil Painting", "prompt": "An oil painting"},
    {"name": "Pencil Sketch", "prompt": "A detailed pencil sketch"},
    {"name": "Watercolor", "prompt": "A watercolor illustration"}
]

def build_prompt(data: dict) -> str:
    """Assemble a structured prompt from user selections.
    
    data keys: medium, shot_type, subject, setting, lighting, camera, styles (list), mood, quality_tags
    """
    parts = []
    # Medium + shot type
    medium = data.get("medium", "A photograph")
    shot = data.get("shot_type", "")
    if shot:
        parts.append(f"{medium}, {shot}")
    else:
        parts.append(medium)
    # Subject
    if data.get("subject"):
        parts.append(f"of {data['subject']}")
    # Setting
    if data.get("setting"):
        parts.append(data["setting"])
    # Lighting
    if data.get("lighting"):
        parts.append(data["lighting"])
    # Camera
    if data.get("camera"):
        parts.append(data["camera"])
    # Styles
    for style_prompt in (data.get("styles") or []):
        parts.append(style_prompt)
    # Mood
    if data.get("mood"):
        parts.append(data["mood"])
    # Quality tags
    if data.get("quality_tags"):
        parts.append(data["quality_tags"])
    
    prompt = ", ".join(parts)
    
    # Build negative prompt
    negatives = []
    for style in STYLE_PRESETS:
        if style["prompt"] in (data.get("styles") or []):
            negatives.append(style["negative"])
    negative = ", ".join(negatives) if negatives else ""
    
    return {"prompt": prompt, "negative_prompt": negative}
