from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    import cv2
except ImportError:
    cv2 = None


@dataclass
class PromptPlan:
    undertone: str = "neutral"
    shade_delta: int = 0
    freckles: bool = False
    spots: bool = False
    gradient: bool = False
    smoothness: float = 0.35

    @classmethod
    def from_text(cls, text: str) -> "PromptPlan":
        t = (text or "").lower()
        plan = cls()
        if any(word in t for word in ["warm", "gold", "golden", "olive", "amber"]):
            plan.undertone = "warm"
        if any(word in t for word in ["cool", "rose", "pink", "blue"]):
            plan.undertone = "cool"
        if any(word in t for word in ["deep", "dark", "darker"]):
            plan.shade_delta -= 24
        if any(word in t for word in ["light", "lighter", "pale"]):
            plan.shade_delta += 22
        if "freckle" in t:
            plan.freckles = True
        if any(word in t for word in ["spot", "spots", "mole", "mark"]):
            plan.spots = True
        if any(word in t for word in ["gradient", "shade", "shading", "undertone"]):
            plan.gradient = True
        if any(word in t for word in ["smooth", "soft", "subtle"]):
            plan.smoothness = 0.5
        if any(word in t for word in ["texture", "detailed", "strong"]):
            plan.smoothness = 0.2
        return plan


def pil_to_rgba_np(image: Image.Image) -> np.ndarray:
    return np.array(image.convert("RGBA"))


def largest_safe_size(image: Image.Image, max_side: int) -> Image.Image:
    w, h = image.size
    if max(w, h) <= max_side:
        return image
    scale = max_side / float(max(w, h))
    return image.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)


def extract_single_portrait_panel(image: Image.Image) -> Tuple[Image.Image, bool]:
    """Turn an accidental model-generated contact sheet into one full-frame portrait.

    Turbo diffusion models occasionally draw a grid even when explicitly prompted for
    one subject. This detects long, high-contrast panel seams and selects the largest
    portrait-shaped cell. Ordinary photographs are returned untouched.
    """
    if cv2 is None or image.width < 220 or image.height < 220:
        return image, False

    original_mode = image.mode
    rgb = np.asarray(image.convert("RGB"))
    height, width = rgb.shape[:2]

    def seam_positions(pixels: np.ndarray, axis: int, threshold: float) -> list[int]:
        delta = np.abs(np.diff(pixels.astype(np.int16), axis=axis)).mean(axis=2)
        scores = (delta > 20).mean(axis=0 if axis == 1 else 1)
        raw = np.flatnonzero(scores > threshold)
        if not len(raw):
            return []
        groups = [[int(raw[0])]]
        for value in raw[1:]:
            if int(value) - groups[-1][-1] <= 3:
                groups[-1].append(int(value))
            else:
                groups.append([int(value)])
        ranked = sorted(
            ((float(scores[group].max()), int(group[int(np.argmax(scores[group]))]) + 1) for group in groups),
            reverse=True,
        )
        selected: list[int] = []
        dimension = pixels.shape[1] if axis == 1 else pixels.shape[0]
        minimum_gap = max(35, dimension // 14)
        for _, position in ranked:
            if all(abs(position - existing) >= minimum_gap for existing in selected):
                selected.append(position)
        return sorted(selected)

    vertical = seam_positions(rgb, axis=1, threshold=.38)
    if not vertical:
        return image, False

    x_cuts = [0, *vertical, width]
    cells = []
    strips_with_horizontal_seams = 0
    for x0, x1 in zip(x_cuts, x_cuts[1:]):
        if x1 - x0 < width * .16:
            continue
        # Panel rows are often staggered, so detect horizontal seams separately
        # inside every column rather than requiring a line across the whole sheet.
        horizontal = seam_positions(rgb[:, x0:x1], axis=0, threshold=.28)
        if horizontal:
            strips_with_horizontal_seams += 1
        y_cuts = [0, *horizontal, height]
        for y0, y1 in zip(y_cuts, y_cuts[1:]):
            cell_width, cell_height = x1 - x0, y1 - y0
            aspect = cell_height / max(cell_width, 1)
            if cell_width >= width * .16 and cell_height >= height * .16 and .75 <= aspect <= 3.5:
                # Prefer a large portrait cell, with a small bias toward the center.
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                center_distance = abs(cx - width / 2) / width + abs(cy - height / 2) / height
                score = cell_width * cell_height * (1.0 - min(center_distance, .8) * .08)
                cells.append((score, x0, y0, x1, y1))
    # A real montage must contain multiple eligible panels and at least one divided
    # column. This avoids reacting to ordinary photographic architecture.
    if len(cells) < 4 or strips_with_horizontal_seams < 1:
        return image, False

    _, x0, y0, x1, y1 = max(cells)
    inset = max(1, min(width, height) // 300)
    crop = image.crop((x0 + inset, y0 + inset, x1 - inset, y1 - inset))
    crop = crop.resize((width, height), Image.Resampling.LANCZOS)
    return crop.convert(original_mode), True


def extract_reference_skin(reference: Image.Image) -> Tuple[np.ndarray, np.ndarray, Dict[str, str]]:
    ref = np.array(largest_safe_size(reference.convert("RGB"), 1200))
    if cv2 is not None:
        ycrcb = cv2.cvtColor(ref, cv2.COLOR_RGB2YCrCb)
        y, cr, cb = cv2.split(ycrcb)
        skin = (cr > 133) & (cr < 180) & (cb > 77) & (cb < 135) & (y > 35)
        skin = skin.astype(np.uint8) * 255
        kernel = np.ones((5, 5), np.uint8)
        skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, kernel)
        skin = cv2.morphologyEx(skin, cv2.MORPH_CLOSE, kernel)
        pixels = ref[skin > 0]
    else:
        r, g, b = ref[:, :, 0], ref[:, :, 1], ref[:, :, 2]
        skin = (r > 45) & (g > 25) & (b > 15) & (r > b) & (r >= g * 0.72) & (g >= b * 0.55)
        pixels = ref[skin]
    if len(pixels) < 50:
        pixels = ref.reshape(-1, 3)
    median = np.median(pixels, axis=0).astype(np.float32)
    texture = np.std(pixels.astype(np.float32), axis=0)
    metrics = {
        "reference_rgb": f"rgb({int(median[0])}, {int(median[1])}, {int(median[2])})",
        "skin_pixels": str(int(len(pixels))),
    }
    return median, texture, metrics


def detect_reference_skin_mask(reference: Image.Image) -> Image.Image:
    """Build a continuous portrait mask; dark facial features are protected during tone transfer."""
    project_root = os.path.dirname(os.path.abspath(__file__))
    rgba = np.array(reference.convert("RGBA"))
    rgb, alpha = rgba[:, :, :3], rgba[:, :, 3]
    yunet_model = os.path.join(project_root, "models", "opencv", "face_detection_yunet_2023mar.onnx")
    if cv2 is not None and os.path.isfile(yunet_model):
        try:
            height, width = rgb.shape[:2]
            detector = cv2.FaceDetectorYN.create(yunet_model, "", (width, height), .55, .3, 5000)
            _, faces = detector.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            if faces is not None and len(faces):
                face = max(faces, key=lambda row: row[2] * row[3])
                x, y, face_width, face_height = [float(v) for v in face[:4]]
                yy, xx = np.ogrid[:height, :width]
                center_x, center_y = x + face_width * .5, y + face_height * .49
                face_region = (((xx - center_x) / max(1, face_width * .49)) ** 2 +
                               ((yy - center_y) / max(1, face_height * .60)) ** 2 <= 1)
                neck_top, neck_bottom = y + face_height * .84, min(height, y + face_height * 1.30)
                progress = np.clip((yy - neck_top) / max(1, neck_bottom - neck_top), 0, 1)
                neck_half = face_width * (.29 - progress * .07)
                neck_region = ((yy >= neck_top) & (yy <= neck_bottom) &
                               (np.abs(xx - center_x) <= neck_half))
                geometry = face_region | neck_region

                # Estimate this person's actual skin chroma from both cheeks. Using
                # the portrait itself is substantially safer than a broad fixed skin
                # threshold and prevents hair, background and clothing leakage.
                lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
                cheek_seed = (
                    ((((xx - (center_x - face_width * .23)) / max(1, face_width * .11)) ** 2 +
                      ((yy - (y + face_height * .57)) / max(1, face_height * .10)) ** 2) <= 1) |
                    ((((xx - (center_x + face_width * .23)) / max(1, face_width * .11)) ** 2 +
                      ((yy - (y + face_height * .57)) / max(1, face_height * .10)) ** 2) <= 1)
                ) & (lab[:, :, 0] > 18)
                cheek_pixels = lab[cheek_seed]
                if len(cheek_pixels) >= 20:
                    skin_lab = np.median(cheek_pixels, axis=0)
                    chroma_distance = np.sqrt(
                        (lab[:, :, 1] - skin_lab[1]) ** 2 + (lab[:, :, 2] - skin_lab[2]) ** 2
                    )
                    light_distance = np.abs(lab[:, :, 0] - skin_lab[0])
                    compatible = (chroma_distance < 27) & (light_distance < 88) & (lab[:, :, 0] > 12)
                    geometry &= compatible

                # YuNet supplies eye, nose and mouth landmarks. Explicit holes keep
                # brows, eyes, nostrils and lips authoritative instead of recoloring them.
                landmarks = np.asarray(face[4:14], dtype=np.float32).reshape(5, 2)
                protected = np.zeros((height, width), dtype=bool)
                for eye_x, eye_y in landmarks[:2]:
                    eye = (((xx - eye_x) / max(1, face_width * .13)) ** 2 +
                           ((yy - eye_y) / max(1, face_height * .065)) ** 2 <= 1)
                    brow = (((xx - eye_x) / max(1, face_width * .15)) ** 2 +
                            ((yy - (eye_y - face_height * .105)) / max(1, face_height * .047)) ** 2 <= 1)
                    protected |= eye | brow
                nose_x, nose_y = landmarks[2]
                protected |= (((xx - nose_x) / max(1, face_width * .078)) ** 2 +
                              ((yy - (nose_y + face_height * .045)) / max(1, face_height * .046)) ** 2 <= 1)
                mouth_center = landmarks[3:5].mean(axis=0)
                mouth_width = max(face_width * .14, abs(float(landmarks[4, 0] - landmarks[3, 0])) * .60)
                protected |= (((xx - mouth_center[0]) / mouth_width) ** 2 +
                              ((yy - mouth_center[1]) / max(1, face_height * .070)) ** 2 <= 1)

                mask = (geometry & ~protected).astype(np.uint8) * 255
                mask[alpha <= 8] = 0
                inset = max(1, round(min(width, height) * .0025))
                mask = cv2.erode(mask, np.ones((inset * 2 + 1, inset * 2 + 1), np.uint8), iterations=1)
                sigma = max(.8, min(width, height) * .0025)
                return Image.fromarray(cv2.GaussianBlur(mask, (0, 0), sigma), "L")
        except (cv2.error, ValueError):
            pass
    if cv2 is not None:
        y, cr, cb = cv2.split(cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb))
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        spread = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
        saturation = spread / np.maximum(1, np.maximum(np.maximum(r, g), b))
        classic = ((cr > 128) & (cr < 190) & (cb > 70) & (cb < 145) &
                   (spread > 6) & (saturation > .07) & (r > b * .88))
        broad = ((r > 28) & (g > 18) & (b > 12) & (r > b * .82) & (r > g * .72) &
                 (spread > 8))
        mask = ((classic | broad) & (y > 20) & (alpha > 8)).astype(np.uint8) * 255
        # A continuous mask avoids block artifacts around eyebrows, eyes, nostrils, and lips. The transfer itself
        # protects dark feature luminance, so holes based on unreliable color thresholds are unnecessary.
        height, width = mask.shape
        yy, xx = np.ogrid[:height, :width]
        face_region = (
            ((((xx - width * .5) / (width * .39)) ** 2 +
              ((yy - height * .49) / (height * .38)) ** 2) <= 1) &
            (yy > height * .20) & (xx > width * .12) & (xx < width * .88)
        )
        neck_half_width = width * (.34 - np.clip(yy / height - .68, 0, .24) * .50)
        neck_region = ((yy > height * .68) & (yy < height * .91) &
                       (np.abs(xx - width * .5) < neck_half_width))
        mask = ((mask > 0) & (face_region | neck_region)).astype(np.uint8) * 255
        short_side = max(1, min(reference.size))
        mask = cv2.GaussianBlur(mask, (0, 0), max(2.0, short_side * .009))
    else:
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        mask = ((r > 45) & (g > 25) & (b > 15) & (r > b) & (r >= g * .72) &
                (g >= b * .55) & (alpha > 8)).astype(np.uint8) * 255
        mask = np.array(Image.fromarray(mask).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1)))
    return Image.fromarray(mask, "L")


def protect_facial_features(reference: Image.Image, mask: Image.Image) -> Image.Image:
    """Remove eyes, brows, nostrils and lips from a user-edited skin mask."""
    if cv2 is None:
        return mask.convert("L")
    project_root = os.path.dirname(os.path.abspath(__file__))
    model = os.path.join(project_root, "models", "opencv", "face_detection_yunet_2023mar.onnx")
    if not os.path.isfile(model):
        return mask.convert("L")
    rgb = np.asarray(reference.convert("RGB"))
    height, width = rgb.shape[:2]
    protected = np.zeros((height, width), dtype=np.uint8)
    try:
        detector = cv2.FaceDetectorYN.create(model, "", (width, height), .55, .3, 5000)
        _, faces = detector.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        if faces is None or not len(faces):
            return mask.convert("L")
        face = max(faces, key=lambda row: row[2] * row[3])
        face_width, face_height = float(face[2]), float(face[3])
        landmarks = np.asarray(face[4:14], dtype=np.float32).reshape(5, 2)
        yy, xx = np.ogrid[:height, :width]
        regions = np.zeros((height, width), dtype=bool)
        for eye_x, eye_y in landmarks[:2]:
            regions |= (((xx - eye_x) / max(1, face_width * .13)) ** 2 +
                        ((yy - eye_y) / max(1, face_height * .065)) ** 2 <= 1)
            regions |= (((xx - eye_x) / max(1, face_width * .15)) ** 2 +
                        ((yy - (eye_y - face_height * .105)) / max(1, face_height * .047)) ** 2 <= 1)
        nose_x, nose_y = landmarks[2]
        regions |= (((xx - nose_x) / max(1, face_width * .078)) ** 2 +
                    ((yy - (nose_y + face_height * .045)) / max(1, face_height * .046)) ** 2 <= 1)
        mouth_center = landmarks[3:5].mean(axis=0)
        mouth_width = max(face_width * .14, abs(float(landmarks[4, 0] - landmarks[3, 0])) * .60)
        regions |= (((xx - mouth_center[0]) / mouth_width) ** 2 +
                    ((yy - mouth_center[1]) / max(1, face_height * .070)) ** 2 <= 1)
        protected[regions] = 255
        protected = cv2.GaussianBlur(protected, (0, 0), max(.7, min(width, height) * .0015))
    except (cv2.error, ValueError):
        return mask.convert("L")
    editable = np.asarray(mask.convert("L").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32)
    editable *= 1.0 - protected.astype(np.float32) / 255.0
    return Image.fromarray(np.clip(editable, 0, 255).astype(np.uint8), "L")


def feather_mask_inward(mask: Image.Image, radius_ratio: float = .035) -> Image.Image:
    """Soften a mask only toward its interior, never leaking beyond user selection."""
    grayscale = np.asarray(mask.convert("L"), dtype=np.uint8)
    if cv2 is None or not np.any(grayscale):
        return mask.convert("L")
    selected = grayscale > 3
    distance = cv2.distanceTransform(selected.astype(np.uint8), cv2.DIST_L2, 5)
    radius = max(2.0, min(grayscale.shape) * radius_ratio)
    # Smoothstep gives a natural transition without a visible linear band.
    ramp = np.clip(distance / radius, 0.0, 1.0)
    ramp = ramp * ramp * (3.0 - 2.0 * ramp)
    feathered = grayscale.astype(np.float32) * ramp
    feathered[~selected] = 0
    return Image.fromarray(np.clip(feathered, 0, 255).astype(np.uint8), "L")


def detect_character_skin_mask(character_rgba: np.ndarray) -> np.ndarray:
    rgb = character_rgba[:, :, :3]
    alpha = character_rgba[:, :, 3]
    gray = (rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114).astype(np.uint8)
    visible = alpha > 8
    linework = (gray < 95) & visible
    fillable = (gray > 150) & visible
    h, w = gray.shape
    bg_seed = ((gray > 210) & visible).astype(np.uint8) * 255
    bg_seed[linework] = 0
    if cv2 is not None:
        flood = np.zeros((h + 2, w + 2), np.uint8)
        flood_img = bg_seed.copy()
        for x, y in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
            cv2.floodFill(flood_img, flood, (x, y), 127)
    else:
        flood_img = bg_seed.copy()
        stack = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        while stack:
            x, y = stack.pop()
            if x < 0 or y < 0 or x >= w or y >= h or flood_img[y, x] != 255:
                continue
            flood_img[y, x] = 127
            stack.extend([(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)])
    internal_light = fillable & (flood_img != 127)
    if internal_light.sum() < 300:
        internal_light = fillable
    if cv2 is not None:
        mask = cv2.morphologyEx(internal_light.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        mask = cv2.GaussianBlur(mask, (0, 0), 1.2)
    else:
        mask_img = Image.fromarray(internal_light.astype(np.uint8) * 255)
        mask_img = mask_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.2))
        mask = np.array(mask_img)
    return mask.astype(np.float32) / 255.0


def apply_prompt_color(color: np.ndarray, plan: PromptPlan) -> np.ndarray:
    out = color.copy()
    if plan.undertone == "warm":
        out += np.array([10, 5, -5], dtype=np.float32)
    elif plan.undertone == "cool":
        out += np.array([-4, 2, 8], dtype=np.float32)
    out += plan.shade_delta
    return np.clip(out, 0, 255)


def add_prompt_details(canvas: np.ndarray, mask: np.ndarray, color: np.ndarray, plan: PromptPlan) -> np.ndarray:
    rng = np.random.default_rng(42)
    out = canvas.copy()
    ys, xs = np.where(mask > 0.35)
    if len(xs) == 0:
        return out
    h, w = mask.shape
    if plan.gradient:
        vertical = np.linspace(1.10, 0.86, h, dtype=np.float32)[:, None]
        out[:, :, :3] = np.clip(out[:, :, :3] * (1 - mask[:, :, None] * 0.20) + out[:, :, :3] * vertical[:, :, None] * mask[:, :, None] * 0.20, 0, 255)
    if plan.freckles or plan.spots:
        count = min(220 if plan.freckles else 55, max(12, len(xs) // 120))
        radius = 1 if plan.freckles else 3
        dot_color = np.clip(color * np.array([0.58, 0.45, 0.38], dtype=np.float32), 0, 255)
        if cv2 is not None:
            for idx in rng.choice(len(xs), size=count, replace=False):
                cv2.circle(out, (int(xs[idx]), int(ys[idx])), radius, dot_color.tolist(), -1, lineType=cv2.LINE_AA)
        else:
            image = Image.fromarray(out.astype(np.uint8), "RGBA")
            draw = ImageDraw.Draw(image)
            fill = tuple(int(v) for v in dot_color.tolist()) + (175,)
            for idx in rng.choice(len(xs), size=count, replace=False):
                x, y = int(xs[idx]), int(ys[idx])
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
            out = np.array(image)
    return out


def process_skin_transfer(character: Image.Image, reference: Image.Image, prompt: str, quality: int = 92):
    quality = int(np.clip(quality, 50, 100))
    character = largest_safe_size(character, 1800)
    char = pil_to_rgba_np(character).astype(np.float32)
    base_rgb = char[:, :, :3]
    alpha = char[:, :, 3:4]
    plan = PromptPlan.from_text(prompt)
    ref_color, ref_texture, metrics = extract_reference_skin(reference)
    target = apply_prompt_color(ref_color, plan)
    mask = detect_character_skin_mask(char.astype(np.uint8))
    gray = (
        base_rgb[:, :, 0] * 0.299 + base_rgb[:, :, 1] * 0.587 + base_rgb[:, :, 2] * 0.114
    ).astype(np.float32) / 255.0
    shade = 0.72 + gray * 0.42
    textured = target[None, None, :] * shade[:, :, None]
    local_noise = np.random.default_rng(7).normal(0, 1, mask.shape).astype(np.float32)
    if cv2 is not None:
        local_noise = cv2.GaussianBlur(local_noise, (0, 0), 2.5)
    else:
        noise_img = Image.fromarray(((local_noise + 3) / 6 * 255).clip(0, 255).astype(np.uint8))
        local_noise = (np.array(noise_img.filter(ImageFilter.GaussianBlur(2.5))).astype(np.float32) / 255 * 6) - 3
    texture_strength = (1.0 - plan.smoothness) * 0.065
    textured += local_noise[:, :, None] * ref_texture[None, None, :] * texture_strength
    blended_rgb = base_rgb * (1 - mask[:, :, None]) + np.clip(textured, 0, 255) * mask[:, :, None]
    line_preserve = gray < (105 / 255.0)
    blended_rgb[line_preserve] = base_rgb[line_preserve]
    output = np.dstack([blended_rgb, alpha]).astype(np.uint8)
    output = add_prompt_details(output, mask, target, plan)
    metrics["mask_coverage"] = f"{mask.mean() * 100:.1f}%"
    metrics["output_quality"] = str(quality)
    return Image.fromarray(output, "RGBA"), plan, metrics
