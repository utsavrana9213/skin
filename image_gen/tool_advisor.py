from typing import Dict, Any, List

TOOLS = {
    "flux_local": {
        "name": "FLUX.1 Schnell (Local)",
        "type": "Open Source / Local",
        "cost": "$0 (own GPU)",
        "watermark": "None",
        "limit": "Unlimited",
        "quality": 5,
        "commercial": True,
        "setup": ["Install ComfyUI", "Download FLUX.1 Schnell model (~12GB)", "Install ComfyUI Manager", "Launch and load FLUX workflow"],
        "url": "https://github.com/comfyanonymous/ComfyUI"
    },
    "sdxl_local": {
        "name": "Stable Diffusion XL (Local)",
        "type": "Open Source / Local",
        "cost": "$0 (own GPU)",
        "watermark": "None",
        "limit": "Unlimited",
        "quality": 5,
        "commercial": True,
        "setup": ["Install Automatic1111 WebUI", "Download Juggernaut XL v10 checkpoint", "Configure SDXL parameters", "Enable ControlNet for composition control"],
        "url": "https://github.com/AUTOMATIC1111/stable-diffusion-webui"
    },
    "flux_hf": {
        "name": "FLUX.1 Schnell (HuggingFace Spaces)",
        "type": "Cloud (Free)",
        "cost": "$0",
        "watermark": "None",
        "limit": "Queue-based",
        "quality": 5,
        "commercial": True,
        "setup": ["Go to huggingface.co/spaces", "Search 'FLUX.1 Schnell'", "Enter prompt and generate", "Download output (no watermark)"],
        "url": "https://huggingface.co/spaces"
    },
    "leonardo": {
        "name": "Leonardo AI",
        "type": "Cloud (Free Tier)",
        "cost": "$0",
        "watermark": "None",
        "limit": "150 tokens/day",
        "quality": 4,
        "commercial": False,
        "setup": ["Sign up at leonardo.ai", "Select Leonardo Kino XL model", "Set resolution to 1024×1024", "Generate (costs ~5-8 tokens per image)"],
        "url": "https://leonardo.ai"
    },
    "gemini": {
        "name": "Google Gemini",
        "type": "Cloud (Free)",
        "cost": "$0",
        "watermark": "Visible logo + SynthID",
        "limit": "~100 images/day",
        "quality": 4,
        "commercial": False,
        "setup": ["Go to gemini.google.com", "Sign in with Google account", "Type image generation request", "Download (small watermark in corner)"],
        "url": "https://gemini.google.com"
    },
    "bing": {
        "name": "Bing Image Creator",
        "type": "Cloud (Free)",
        "cost": "$0",
        "watermark": "C2PA metadata",
        "limit": "15 boosts/day",
        "quality": 4,
        "commercial": True,
        "setup": ["Go to bing.com/images/create", "Sign in with Microsoft account", "Enter prompt", "Download from results"],
        "url": "https://www.bing.com/images/create"
    },
    "ideogram": {
        "name": "Ideogram",
        "type": "Cloud (Free Tier)",
        "cost": "$0",
        "watermark": "Visible watermark",
        "limit": "10 credits/day",
        "quality": 4,
        "commercial": False,
        "setup": ["Go to ideogram.ai", "Sign up for free", "Enter prompt", "Best for text-in-image generation"],
        "url": "https://ideogram.ai"
    },
    "draw_things": {
        "name": "Draw Things (macOS)",
        "type": "Local App",
        "cost": "$0",
        "watermark": "None",
        "limit": "Unlimited",
        "quality": 5,
        "commercial": True,
        "setup": ["Download from Mac App Store", "Open app (auto-downloads models)", "Select FLUX.1 Schnell or SDXL model", "Enter prompt and generate"],
        "url": "https://apps.apple.com/app/draw-things/id6444050820"
    }
}

def get_recommendation(answers: Dict[str, Any]) -> Dict[str, Any]:
    """Get tool recommendation based on user answers.
    
    Expected keys: has_gpu, vram_gb, needs_text, needs_watermark_free, use_case, volume
    """
    has_gpu = answers.get("has_gpu", False)
    vram_gb = int(answers.get("vram_gb", 0))
    needs_text = answers.get("needs_text", False)
    needs_watermark_free = answers.get("needs_watermark_free", True)
    use_case = answers.get("use_case", "general")
    volume = answers.get("volume", "low")
    
    primary = None
    backup = None
    reason = ""
    
    # Decision tree
    if needs_text:
        primary = "ideogram"
        backup = "flux_local" if has_gpu and vram_gb >= 8 else "flux_hf"
        reason = "Ideogram is the only free tool that reliably renders text inside images. Use your backup tool for the final render if you need watermark-free output."
    elif has_gpu and vram_gb >= 12:
        primary = "flux_local"
        backup = "sdxl_local"
        reason = f"With {vram_gb}GB VRAM, you can run FLUX.1 Schnell locally for unlimited, watermark-free generation. SDXL offers the widest range of fine-tuned models."
    elif has_gpu and vram_gb >= 8:
        primary = "flux_local"
        backup = "sdxl_local"
        reason = "With 8GB VRAM, use quantized GGUF versions of FLUX. SDXL models also work well at this VRAM level."
    elif needs_watermark_free:
        if volume in ["high", "unlimited"]:
            primary = "flux_hf"
            backup = "leonardo"
            reason = "HuggingFace Spaces runs FLUX for free with no watermarks. Leonardo AI gives clean output but has daily token limits."
        else:
            primary = "leonardo"
            backup = "flux_hf"
            reason = "Leonardo AI produces clean, watermark-free images. For higher volume, fall back to HuggingFace Spaces."
    else:
        if volume in ["high", "unlimited"]:
            primary = "gemini"
            backup = "bing"
            reason = "Google Gemini offers ~100 images/day for rapid iteration. Bing Image Creator provides an additional 15 boosts/day."
        else:
            primary = "gemini"
            backup = "leonardo"
            reason = "Gemini offers excellent photorealism with generous daily limits. Leonardo provides more style control."
    
    # macOS-specific recommendation
    is_mac = True  # We know user is on macOS
    mac_note = "Since you're on macOS, Draw Things is also an excellent zero-setup option that runs locally on Apple Silicon." if is_mac else ""
    
    # Build comparison table
    all_tools_scored = []
    for key, tool in TOOLS.items():
        tool_score = 0
        if needs_watermark_free and tool["watermark"] == "None":
            tool_score += 3
        if not needs_watermark_free:
            tool_score += 1
        tool_score += tool["quality"]
        if volume in ["high", "unlimited"] and tool["limit"] == "Unlimited":
            tool_score += 3
        if tool["commercial"]:
            tool_score += 1
        all_tools_scored.append({**tool, "key": key, "relevance_score": tool_score})
    
    all_tools_scored.sort(key=lambda x: x["relevance_score"], reverse=True)
    
    return {
        "primary": TOOLS[primary],
        "primary_key": primary,
        "backup": TOOLS[backup],
        "backup_key": backup,
        "reason": reason,
        "mac_note": mac_note,
        "all_tools": all_tools_scored
    }
