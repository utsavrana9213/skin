import base64
import json
from flask import Blueprint, render_template, request, jsonify
from .prompt_data import (
    LIGHTING_PRESETS, CAMERA_PRESETS, STYLE_PRESETS,
    SHOT_TYPES, MEDIUM_TYPES, build_prompt
)
from .quality_analyzer import QualityAnalyzer
from .hf_generator import HFGenerator
from .tool_advisor import get_recommendation, TOOLS

generator_bp = Blueprint("generator", __name__, url_prefix="/generator")
analyzer = QualityAnalyzer()
hf_gen = HFGenerator()

@generator_bp.route("/")
def prompt_builder():
    return render_template("generator/prompt_builder.html",
        lighting=LIGHTING_PRESETS,
        cameras=CAMERA_PRESETS,
        styles=STYLE_PRESETS,
        shots=SHOT_TYPES,
        mediums=MEDIUM_TYPES
    )

@generator_bp.route("/build-prompt", methods=["POST"])
def build_prompt_api():
    data = request.get_json(force=True)
    result = build_prompt(data)
    return jsonify(result)

@generator_bp.route("/generate")
def generate_page():
    prompt = request.args.get("prompt", "")
    negative = request.args.get("negative", "")
    return render_template("generator/generate.html", prompt=prompt, negative=negative)

@generator_bp.route("/generate", methods=["POST"])
def generate_image():
    data = request.get_json(force=True)
    prompt = data.get("prompt", "")
    width = int(data.get("width", 1024))
    height = int(data.get("height", 1024))
    seed = data.get("seed")
    api_token = data.get("api_token", "")
    if seed is not None and seed != "":
        seed = int(seed)
    else:
        seed = None
    
    img_bytes, error = hf_gen.generate(prompt, width, height, seed, api_token)
    if error:
        return jsonify({"error": error}), 400
    
    b64 = base64.b64encode(img_bytes).decode("ascii")
    return jsonify({"image": f"data:image/png;base64,{b64}"})

@generator_bp.route("/analyze")
def analyze_page():
    return render_template("generator/quality_analyzer.html")

@generator_bp.route("/analyze", methods=["POST"])
def analyze_image():
    file = request.files.get("image")
    if not file:
        return jsonify({"error": "No image uploaded"}), 400
    image_bytes = file.read()
    report = analyzer.analyze(image_bytes)
    return jsonify(report)

@generator_bp.route("/compare")
def compare_page():
    return render_template("generator/comparison_lab.html")

@generator_bp.route("/compare", methods=["POST"])
def compare_images():
    ref_file = request.files.get("reference")
    gen_file = request.files.get("generated")
    if not ref_file or not gen_file:
        return jsonify({"error": "Both images are required"}), 400
    
    ref_bytes = ref_file.read()
    gen_bytes = gen_file.read()
    
    ref_report = analyzer.analyze(ref_bytes)
    gen_report = analyzer.analyze(gen_bytes)
    
    # Compute SSIM if possible
    ssim_score = None
    try:
        import cv2
        import numpy as np
        ref_arr = np.frombuffer(ref_bytes, np.uint8)
        gen_arr = np.frombuffer(gen_bytes, np.uint8)
        ref_img = cv2.imdecode(ref_arr, cv2.IMREAD_COLOR)
        gen_img = cv2.imdecode(gen_arr, cv2.IMREAD_COLOR)
        
        # Resize to same dimensions for comparison
        h = min(ref_img.shape[0], gen_img.shape[0], 512)
        w = min(ref_img.shape[1], gen_img.shape[1], 512)
        ref_resized = cv2.resize(ref_img, (w, h))
        gen_resized = cv2.resize(gen_img, (w, h))
        
        try:
            from skimage.metrics import structural_similarity
            ssim_score = round(structural_similarity(ref_resized, gen_resized, channel_axis=2), 4)
        except ImportError:
            # Fallback: simple correlation
            ref_gray = cv2.cvtColor(ref_resized, cv2.COLOR_BGR2GRAY).astype(float)
            gen_gray = cv2.cvtColor(gen_resized, cv2.COLOR_BGR2GRAY).astype(float)
            correlation = np.corrcoef(ref_gray.flatten(), gen_gray.flatten())[0, 1]
            ssim_score = round(float(correlation), 4)
    except Exception:
        pass
    
    # Color difference
    color_diff = None
    try:
        ref_mean = np.mean(ref_resized, axis=(0, 1))
        gen_mean = np.mean(gen_resized, axis=(0, 1))
        color_diff = round(float(np.sqrt(np.sum((ref_mean - gen_mean) ** 2))), 2)
    except Exception:
        pass
    
    return jsonify({
        "reference": ref_report,
        "generated": gen_report,
        "comparison": {
            "ssim": ssim_score,
            "color_difference": color_diff,
            "resolution_match": ref_report.get("dimensions") == gen_report.get("dimensions")
        }
    })

@generator_bp.route("/advisor")
def advisor_page():
    return render_template("generator/advisor.html", tools=TOOLS)

@generator_bp.route("/advisor", methods=["POST"])
def advisor_recommend():
    answers = request.get_json(force=True)
    result = get_recommendation(answers)
    return jsonify(result)
