from __future__ import annotations

import base64
import io
import os
import secrets
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path

from flask import Flask, render_template, request
from PIL import Image

from skin_processor import PromptPlan, process_skin_transfer


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 18 * 1024 * 1024

PROJECT_ROOT = Path(__file__).resolve().parent
SD_CLI = PROJECT_ROOT / "vendor" / "stable-diffusion.cpp" / "sd-cli"
SD_MODEL = PROJECT_ROOT / "models" / "sd_turbo-f16-q8_0.gguf"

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
        return {"ready": True, "progress": 100, "message": "Local image model ready"}

    return {
        "ready": False,
        "progress": 0,
        "message": "Finishing the free local image model setup",
    }


@app.post("/api/generate-character")
def generate_character():
    if os.environ.get("VERCEL"):
        return {
            "error": (
                "This Vercel deployment cannot run the 12 GB local image model. "
                "Connect a GPU image service to enable generation on the public website."
            )
        }, 503
    prompt = request.form.get("prompt", "").strip()
    style = request.form.get("style", "Realistic portrait").strip()
    skin_tone = request.form.get("skin_tone", "#a86b43").strip()
    populations = request.form.get("populations", "").strip()
    variation = request.form.get("variation", "1").strip()
    image_size = request.form.get("image_size", "1K")
    width, height = (640, 768) if image_size == "2K" else (512, 640)

    detailed_prompt = (
        f"Create one original {style} character image. {prompt or 'A compelling human character portrait.'} "
        f"The creative ancestry brief is: {populations or 'a diverse multi-ancestry character'}, with a target "
        f"skin color around {skin_tone}. Blend the requested visual influences naturally and respectfully; avoid "
        "caricature, costume stereotypes, labels, flags, split faces, comparison charts, collages, and text. "
        "Show one distinct adult fictional person with believable anatomy, detailed eyes, natural skin texture, "
        "coherent lighting, a complete composed scene, and professional image quality. "
        f"This is variation {variation}; use a new identity, pose, clothing, hairstyle, expression, camera angle, "
        "and background while keeping the ancestry brief and skin-tone direction."
    )

    if not SD_CLI.is_file() or not SD_MODEL.is_file():
        return {"error": "The local image model setup is not complete yet. Try again after the ready message appears."}, 503

    try:
        with tempfile.TemporaryDirectory(prefix="race-mixer-") as temp_dir:
            output_path = Path(temp_dir) / "character.png"
            command = [
                str(SD_CLI),
                "--model", str(SD_MODEL),
                "--prompt", detailed_prompt,
                "--negative-prompt", "deformed, duplicate, extra face, extra limbs, bad anatomy, blurry, low quality, text, watermark, stereotype, caricature",
                "--output", str(output_path),
                "--width", str(width),
                "--height", str(height),
                "--steps", "4",
                "--cfg-scale", "1.0",
                "--sampling-method", "euler_a",
                "--seed", str(secrets.randbelow(2_147_483_647)),
                "--vae-tiling",
            ]
            completed = subprocess.run(
                command,
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=360,
                check=False,
            )
            if completed.returncode != 0 or not output_path.is_file():
                detail = (completed.stderr or completed.stdout).strip().splitlines()
                message = detail[-1] if detail else "The local image engine stopped unexpectedly."
                return {"error": f"Local image generation failed: {message}"}, 502
            encoded = base64.b64encode(output_path.read_bytes()).decode("ascii")
    except subprocess.TimeoutExpired:
        return {"error": "Image generation took too long. Close memory-heavy apps and try again."}, 504
    except Exception as exc:
        return {"error": f"Local image generation failed: {exc}"}, 502
    return {"image": f"data:image/png;base64,{encoded}", "prompt": detailed_prompt}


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
