from __future__ import annotations

import base64
import io
import json
import os
import secrets
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from PIL import Image, ImageOps

from image_edit_provider import (EditRequest, ImageEditError, LocalStableDiffusionEditProvider,
                                 get_image_edit_provider)
from skin_processor import (PromptPlan, detect_reference_skin_mask, extract_reference_skin,
                            extract_single_portrait_panel, process_skin_transfer,
                            protect_facial_features, feather_mask_inward)


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 18 * 1024 * 1024
_edit_requests = defaultdict(deque)

PROJECT_ROOT = Path(__file__).resolve().parent
SD_CLI = PROJECT_ROOT / "vendor" / "stable-diffusion.cpp" / "sd-cli"
SD_MODEL = PROJECT_ROOT / "models" / "sd_turbo-f16-q8_0.gguf"

STYLE_PROMPTS = {
    "cute anime": "polished cute anime portrait, expressive symmetrical eyes, clean cel shading, crisp line art, appealing modern anime key visual",
    "anime character": "high-quality Japanese anime character portrait, precise ink lines, refined cel shading, expressive detailed eyes, production animation key art",
    "professional photo": "professional studio portrait photograph, realistic lens rendering, natural skin texture, sharp eyes, softbox lighting, editorial photography",
    "realistic portrait": "photorealistic portrait photograph, anatomically accurate face, natural skin pores, sharp focus, cinematic soft lighting",
    "fantasy character": "premium fantasy character portrait, intricate costume, cinematic fantasy lighting, detailed digital painting, concept art quality",
    "oil painting": "traditional fine-art oil portrait, visible controlled brushwork, layered pigments, classical composition, museum-quality painting",
    "concept sketch": "single polished character concept sketch, confident pencil and ink lines, restrained shading, clean presentation",
    "editorial concept art": "sophisticated editorial character illustration, bold intentional shapes, refined color palette, publication-quality concept art",
    "character design sheet": "single full-body character design presentation, one character and one pose only, clean neutral backdrop, polished production design art",
}

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_PROMPT_MODEL = os.environ.get("OLLAMA_PROMPT_MODEL", "qwen3.5:9b")


def ollama_portrait_prompt(style: str, user_prompt: str, skin_tone: str,
                           populations: str = "") -> str:
    """Ask Ollama to turn the controls into a concise image-model prompt.

    Ollama 0.33.x currently disables output from its image models, so Ollama
    plans the image and the bundled local diffusion runtime renders the pixels.
    No uploaded pixels or browser filters are used by this generation path.
    """
    direction = STYLE_PROMPTS.get(style.lower(), f"polished {style} portrait")
    population_hint = f"Optional visual context: {populations}." if populations else ""
    instruction = f"""Write one compact text-to-image prompt, with no commentary.
Create a NEW image rather than editing, tracing, compositing, or recoloring an existing image.
Style: {direction}
User concept: {user_prompt or 'a compelling original professional portrait'}
Required skin base color: {skin_tone}. Keep this shade naturally consistent across face, ears, neck and any visible skin while retaining realistic highlights, shadows, undertones and pores.
{population_hint}
Exactly one adult person, one face, one uninterrupted frame, centered head-and-shoulders composition.
Preserve anatomically correct eyes, brows, nose, lips and hair. Neutral coherent lighting. No painted patches, flat fill, masks, split tones, collage, grid, captions, watermark, duplicate person, or color bleeding onto hair, eyes, lips, clothes or background."""
    payload = json.dumps({
        "model": OLLAMA_PROMPT_MODEL,
        "prompt": instruction,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 220},
    }).encode("utf-8")
    call = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(call, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
        generated = str(result.get("response", "")).strip().strip('"')
        if generated:
            return generated
    except (OSError, ValueError, urllib.error.URLError):
        app.logger.exception("Ollama prompt planning failed")
    return (
        f"{direction}. Create a new image of exactly one adult person and one face, centered head-and-shoulders. "
        f"{user_prompt or 'Compelling original portrait.'} Natural skin base color {skin_tone}, consistent on face, "
        "ears and neck with realistic pores, highlights, shadows and undertones. Anatomically correct eyes, brows, "
        "nose and lips; coherent neutral lighting; no painted patches, collage, text or color bleeding."
    )

# Register the image generation toolkit blueprint
from image_gen.routes import generator_bp
app.register_blueprint(generator_bp)


def image_to_data_url(image: Image.Image, quality: int = 92) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def uploaded_image(name: str) -> Image.Image:
    file = request.files.get(name)
    if not file or not file.filename:
        raise ValueError(f"Missing upload: {name}")
    return Image.open(file.stream).convert("RGBA")


def validated_upload(name: str, max_pixels: int = 25_000_000) -> Image.Image:
    file = request.files.get(name)
    if not file or not file.filename:
        raise ValueError(f"Missing upload: {name}")
    head = file.stream.read(32)
    file.stream.seek(0)
    allowed = (head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff") or
               (head.startswith(b"RIFF") and head[8:12] == b"WEBP"))
    if not allowed:
        raise ValueError("Use a genuine JPG, PNG, or WebP image.")
    image = Image.open(file.stream)
    image.verify()
    file.stream.seek(0)
    image = Image.open(file.stream).convert("RGBA")
    if image.width * image.height > max_pixels:
        raise ValueError("Image dimensions are too large (maximum 25 megapixels).")
    return image


def enforce_edit_rate_limit(limit: int = 6, window_seconds: int = 60) -> None:
    key = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",", 1)[0].strip()
    now = time.monotonic()
    bucket = _edit_requests[key]
    while bucket and now - bucket[0] > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        raise ValueError("Too many AI edits. Wait a minute, then retry.")
    bucket.append(now)


def _find_generated_image(value):
    """Find image bytes in either Gemini Interactions or generateContent output."""
    if isinstance(value, dict):
        mime = value.get("mime_type") or value.get("mimeType")
        data = value.get("data")
        if data and isinstance(mime, str) and mime.startswith("image/"):
            return data, mime
        inline = value.get("inlineData") or value.get("inline_data")
        if isinstance(inline, dict):
            found = _find_generated_image(inline)
            if found:
                return found
        for child in value.values():
            found = _find_generated_image(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_generated_image(child)
            if found:
                return found
    return None


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/local-model-status")
def local_model_status():
    if os.environ.get("VERCEL"):
        return {
            "ready": False,
            "progress": 0,
            "hosted": True,
            "message": "Website is live; cloud image generation needs a GPU service",
        }
    if SD_CLI.is_file() and SD_MODEL.is_file() and SD_MODEL.stat().st_size > 1_000_000_000:
        return {"ready": True, "progress": 100, "message": "Ollama-guided local image model ready"}

    return {
        "ready": False,
        "progress": 0,
        "message": "Finishing the free local image model setup",
    }


@app.post("/api/generate-character")
def generate_character():
    style = request.form.get("style", "Realistic portrait").strip()
    skin_tone = request.form.get("skin_tone", "#a86b43").strip()
    if style.lower().startswith("none"):
        try:
            inspiration = validated_upload("reference")
            if request.files.get("skin_mask"):
                mask = validated_upload("skin_mask").convert("L").resize(inspiration.size, Image.Resampling.LANCZOS)
            else:
                mask = detect_reference_skin_mask(inspiration)
            if mask.getbbox() is None:
                raise ValueError("No visible skin region was detected in the inspiration image.")
            result = get_image_edit_provider().edit(EditRequest(
                target=inspiration, reference=inspiration, mask=mask, tone_hex=skin_tone,
                shade_name="selected", lighting_name="original", lighting_hex="#ffffff", lighting_intensity=0,
                remove_background=False, preserve_exact=True,
            ))
            return {"image": image_to_data_url(result), "prompt": "Local AI skin-tone swap on inspiration image"}
        except (ValueError, ImageEditError) as exc:
            return {"error": str(exc)}, 400
        except Exception:
            app.logger.exception("Inspiration skin-tone edit failed")
            return {"error": "The local inspiration edit could not be completed. Please retry."}, 500
    if os.environ.get("VERCEL"):
        return {
            "error": (
                "This Vercel deployment cannot run the 12 GB local image model. "
                "Connect a GPU image service to enable generation on the public website."
            )
        }, 503
    prompt = request.form.get("prompt", "").strip()
    populations = request.form.get("populations", "").strip()
    variation = request.form.get("variation", "1").strip()
    image_size = request.form.get("image_size", "1K")
    width, height = (1024, 1344) if image_size == "2K" else (768, 1024)
    # SD-Turbo was trained on square compositions. Rendering it directly on a tall
    # canvas makes it tile several portraits; compose square, then frame one portrait.
    render_side = 768 if image_size == "2K" else 512
    # Generation styles always create new pixels. The upload/mask is deliberately
    # excluded here; it remains available only in the explicit "None — edit" mode.
    inspiration = None
    detailed_prompt = ollama_portrait_prompt(style, prompt, skin_tone, populations)

    if not SD_CLI.is_file() or not SD_MODEL.is_file():
        return {"error": "The local image model setup is not complete yet. Try again after the ready message appears."}, 503

    try:
        with tempfile.TemporaryDirectory(prefix="race-mixer-") as temp_dir:
            output_path = Path(temp_dir) / "character.png"
            generated = None
            panel_extracted = False
            for attempt in range(2):
                attempt_path = Path(temp_dir) / f"character-{attempt}.png"
                retry_direction = "" if attempt == 0 else " One close face only, no lineup."
                command = [
                    str(SD_CLI), "--model", str(SD_MODEL),
                    "--prompt", detailed_prompt + retry_direction,
                    "--negative-prompt", "multiple people, group, duplicate face, collage, grid, panels, contact sheet, character sheet, multiple views, text, blurry, pixelated, unfinished face, deformed, bad anatomy, low quality",
                    "--output", str(attempt_path), "--width", str(render_side), "--height", str(render_side),
                    "--steps", "4", "--cfg-scale", "1.5", "--sampling-method", "euler_a",
                    "--seed", str(secrets.randbelow(2_147_483_647)), "--vae-tiling",
                ]
                completed = subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True,
                                           timeout=420, check=False)
                if completed.returncode != 0 or not attempt_path.is_file():
                    detail = (completed.stderr or completed.stdout).strip().splitlines()
                    message = detail[-1] if detail else "The local image engine stopped unexpectedly."
                    return {"error": f"Local image generation failed: {message}"}, 502
                raw = Image.open(attempt_path).copy()
                generated, panel_extracted = extract_single_portrait_panel(raw)
                if not panel_extracted:
                    break
            source_width, source_height = generated.size
            target_ratio = width / height
            if source_width / source_height > target_ratio:
                crop_width = max(1, round(source_height * target_ratio))
                left = (source_width - crop_width) // 2
                generated = generated.crop((left, 0, left + crop_width, source_height))
            else:
                crop_height = max(1, round(source_width / target_ratio))
                top = (source_height - crop_height) // 2
                generated = generated.crop((0, top, source_width, top + crop_height))
            generated = generated.resize((width, height), Image.Resampling.LANCZOS)
            generated.save(output_path, "PNG", optimize=True)
            encoded = base64.b64encode(output_path.read_bytes()).decode("ascii")
    except subprocess.TimeoutExpired:
        return {"error": "Image generation took too long. Close memory-heavy apps and try again."}, 504
    except Exception as exc:
        return {"error": f"Local image generation failed: {exc}"}, 502
    return {
        "image": f"data:image/png;base64,{encoded}",
        "prompt": detailed_prompt,
        "new_image": True,
        "provider": "Ollama prompt planning + local diffusion rendering",
    }


@app.get("/api/skin-transfer/status")
def skin_transfer_status():
    provider = get_image_edit_provider()
    return {"configured": getattr(provider, "configured", True), "provider": "Free local image generation"}


@app.post("/api/skin/analyze")
def analyze_skin():
    try:
        image = validated_upload("reference")
        color, _, metrics = extract_reference_skin(image)
        rgb = [int(round(value)) for value in color]
        tone = "#" + "".join(f"{value:02x}" for value in rgb)
        pixels = int(metrics["skin_pixels"])
        total = max(1, image.width * image.height)
        confidence = min(0.98, max(0.18, pixels / total * 5))
        return jsonify({"tone": tone, "rgb": rgb, "confidence": round(confidence, 2),
                        "label": "Automatically estimated", "needs_manual": confidence < .42})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/face-mask")
def face_mask_api():
    try:
        image = validated_upload("reference")
        mask = detect_reference_skin_mask(image)
        return jsonify({"mask": image_to_data_url(mask.convert("RGBA")), "width": image.width, "height": image.height})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/skin-transfer")
def generate_skin_transfer():
    try:
        enforce_edit_rate_limit()
        target = validated_upload("target")
        reference = validated_upload("reference")
        mask = validated_upload("mask").convert("L")
        if mask.size != target.size:
            mask = mask.resize(target.size, Image.Resampling.NEAREST)
        if mask.getbbox() is None:
            raise ValueError("Paint at least one skin area in the mask before applying.")
        edit = EditRequest(
            target=target, reference=reference, mask=mask,
            tone_hex=request.form.get("tone", "#a86b43"),
            shade_name=request.form.get("shade", "Neutral"),
            lighting_name=request.form.get("lighting", "Neutral studio"),
            lighting_hex=request.form.get("lighting_color", "#ffffff"),
            lighting_intensity=max(0, min(100, int(request.form.get("lighting_intensity", "0")))),
        )
        result = get_image_edit_provider().edit(edit)
        return jsonify({"image": image_to_data_url(result), "width": result.width, "height": result.height})
    except (ValueError, ImageEditError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        app.logger.exception("Skin transfer failed")
        return jsonify({"error": "The generated edit could not be completed. Please retry."}), 500


@app.post("/process")
def process():
    try:
        character = uploaded_image("character")
        reference = uploaded_image("reference")
        prompt = request.form.get("prompt", "")
        quality = int(request.form.get("quality", "92"))
        result, plan, metrics = process_skin_transfer(character, reference, prompt, quality)
        return render_template(
            "preview.html",
            character_url=image_to_data_url(character),
            reference_url=image_to_data_url(reference),
            result_url=image_to_data_url(result, quality),
            prompt=prompt,
            quality=quality,
            plan=asdict(plan),
            metrics=metrics,
        )
    except Exception as exc:
        return render_template("error.html", message=str(exc)), 400


@app.get("/about")
def about():
    return render_template("about.html")


@app.route("/help", methods=["GET", "POST"])
def help_page():
    plan = None
    prompt = ""
    if request.method == "POST":
        prompt = request.form.get("prompt", "")
        plan = asdict(PromptPlan.from_text(prompt))
    return render_template("help.html", prompt=prompt, plan=plan)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
