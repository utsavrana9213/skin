from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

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
