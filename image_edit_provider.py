from __future__ import annotations

import base64
import io
import json
import os
import secrets
import subprocess
import tempfile
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass

from PIL import Image

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SD_CLI = os.path.join(PROJECT_ROOT, "vendor", "stable-diffusion.cpp", "sd-cli")
SD_MODEL = os.path.join(PROJECT_ROOT, "models", "sd_turbo-f16-q8_0.gguf")


class ImageEditError(RuntimeError):
    pass


@dataclass(frozen=True)
class EditRequest:
    target: Image.Image
    reference: Image.Image
    mask: Image.Image
    tone_hex: str
    shade_name: str
    lighting_name: str
    lighting_hex: str
    lighting_intensity: int
    remove_background: bool = False
    preserve_exact: bool = False


class ImageEditProvider(ABC):
    @abstractmethod
    def edit(self, edit: EditRequest) -> Image.Image:
        """Return a newly generated image; never mutate the supplied images."""


class LocalStableDiffusionEditProvider(ImageEditProvider):
    """Free, offline masked img2img using the project's stable-diffusion.cpp runtime."""

    @property
    def configured(self) -> bool:
        return os.path.isfile(SD_CLI) and os.path.isfile(SD_MODEL) and os.path.getsize(SD_MODEL) > 1_000_000_000

    def edit(self, edit: EditRequest) -> Image.Image:
        if not self.configured:
            raise ImageEditError("The free local image model is not ready yet.")
        original = edit.target.convert("RGBA")
        if edit.preserve_exact:
            exact_mask = edit.mask.convert("L").resize(original.size, Image.Resampling.LANCZOS)
            result = self._calibrate_tone(original, original, exact_mask, edit.tone_hex)
            result.putalpha(original.getchannel("A"))
            return result
        original_size = original.size
        scale = min(1.0, 768 / max(original_size))
        width = max(64, int(original.width * scale) // 64 * 64)
        height = max(64, int(original.height * scale) // 64 * 64)
        working = original.resize((width, height), Image.Resampling.LANCZOS)
        mask = edit.mask.convert("L").resize((width, height), Image.Resampling.LANCZOS)
        # Stable Diffusion masks use white for the regenerated region.
        prompt = (
            "Professional photographic enhancement of the exact same uploaded person. Edit only human skin inside "
            f"the supplied mask and make its natural base skin tone match {edit.tone_hex}. Seamlessly integrate the "
            "tone with the photograph's existing illumination: preserve pores, fine texture, highlights, midtones, "
            "shadows, subsurface variation and edge transitions. Preserve the exact identity, facial geometry, eyes, "
            "eyebrows, nose, nostrils, lips, teeth, hair, ears, expression, pose, clothes, background, crop and lens "
            "detail. The result must look like one untouched professional photograph, never painted or colorized. "
            f"Keep {edit.lighting_name.lower()} at {edit.lighting_intensity} percent with color {edit.lighting_hex}."
        )
        negative = (
            "changed identity, changed face, changed eyes, changed nose, changed mouth, changed pose, changed clothes, "
            "changed hair, changed background, flat color overlay, paint, patchy skin, hard mask edge, color bleeding, "
            "plastic skin, overexposed skin, blurry detail, deformed face, text, watermark"
        )
        try:
            with tempfile.TemporaryDirectory(prefix="toneforge-local-") as folder:
                init_path = os.path.join(folder, "target.png")
                mask_path = os.path.join(folder, "mask.png")
                output_path = os.path.join(folder, "result.png")
                working.convert("RGB").save(init_path, "PNG")
                mask.save(mask_path, "PNG")
                command = [
                    SD_CLI, "--model", SD_MODEL, "--init-img", init_path, "--mask", mask_path,
                    "--prompt", prompt, "--negative-prompt", negative, "--output", output_path,
                    "--width", str(width), "--height", str(height), "--steps", "4", "--strength", "0.12",
                    "--cfg-scale", "1.0", "--sampling-method", "euler_a",
                    "--seed", str(secrets.randbelow(2_147_483_647)), "--vae-tiling",
                ]
                completed = subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=360, check=False)
                if completed.returncode != 0 or not os.path.isfile(output_path):
                    detail = (completed.stderr or completed.stdout).strip().splitlines()
                    raise ImageEditError(f"Local image generation failed: {detail[-1] if detail else 'unknown error'}")
                generated = Image.open(output_path).convert("RGBA")
        except subprocess.TimeoutExpired as exc:
            raise ImageEditError("Local image generation took too long. Close memory-heavy apps and retry.") from exc

        generated = self._calibrate_tone(generated, working, mask, edit.tone_hex)
        # Use generated pixels only inside the approved region; the soft mask prevents visible block edges.
        protected = Image.composite(generated, working, mask)
        protected.putalpha(working.getchannel("A"))
        if protected.size != original_size:
            protected = protected.resize(original_size, Image.Resampling.LANCZOS)
            full_mask = edit.mask.convert("L").resize(original_size, Image.Resampling.LANCZOS)
            protected = Image.composite(protected, original, full_mask)
        protected.putalpha(original.getchannel("A"))
        if edit.remove_background:
            protected = self._remove_background(protected)
        return protected

    @staticmethod
    def _calibrate_tone(generated: Image.Image, original: Image.Image, mask: Image.Image, tone_hex: str,
                        max_light_shift: float = 32.0, blend_strength: float = .88) -> Image.Image:
        """Anchor generated skin to an exact hue while keeping the original face structure authoritative."""
        import numpy as np

        pixels = np.array(original.convert("RGBA"), dtype=np.float32)
        weights = np.array(mask.convert("L"), dtype=np.float32) / 255.0
        active = weights > .12
        if not np.any(active):
            return original
        clean = tone_hex.lstrip("#")
        if len(clean) != 6:
            return original
        target = np.array([int(clean[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)
        base_rgb = pixels[:, :, :3]
        try:
            import cv2
            base_lab = cv2.cvtColor(base_rgb.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
            target_lab = cv2.cvtColor(target.astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
            median_lab = np.median(base_lab[active], axis=0)
            # Lab separates perceived lightness from hue. Move the median skin lightness
            # toward the swatch while retaining every local highlight and shadow.
            light_shift = np.clip(target_lab[0] - median_lab[0], -max_light_shift, max_light_shift)
            feature_protection = np.clip((base_lab[:, :, 0] - 10.0) / 34.0, 0.0, 1.0)
            toned_lab = base_lab.copy()
            toned_lab[:, :, 0] = np.clip(base_lab[:, :, 0] + light_shift * feature_protection, 2, 252)
            # Anchor hue/chroma to the selected swatch, retaining a small amount of
            # local color variation so cheeks and shadows do not become flat paint.
            for channel in (1, 2):
                variation = (base_lab[:, :, channel] - median_lab[channel]) * .16
                toned_lab[:, :, channel] = np.clip(target_lab[channel] + variation, 0, 255)
            toned = cv2.cvtColor(toned_lab.astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)
        except ImportError:
            luminance = base_rgb[:, :, 0] * .2126 + base_rgb[:, :, 1] * .7152 + base_rgb[:, :, 2] * .0722
            target_luminance = max(12.0, float(target @ np.array([.2126, .7152, .0722], dtype=np.float32)))
            light_shift = np.clip(target_luminance - float(np.median(luminance[active])), -max_light_shift, max_light_shift)
            transferred = np.clip(luminance + light_shift, 4.0, 246.0)
            toned = np.clip((target / target_luminance)[None, None, :] * transferred[:, :, None], 0, 255)
        strength = (weights * blend_strength)[:, :, None]
        pixels[:, :, :3] = base_rgb * (1 - strength) + toned * strength
        return Image.fromarray(pixels.astype(np.uint8), "RGBA")

    @staticmethod
    def _remove_background(image: Image.Image) -> Image.Image:
        """Remove a portrait background locally with GrabCut and a softly feathered alpha edge."""
        try:
            import cv2
            import numpy as np
        except ImportError:
            return image
        rgba = np.array(image.convert("RGBA"))
        h, w = rgba.shape[:2]
        if min(h, w) < 32:
            return image
        bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
        segmentation = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
        border = max(2, int(min(h, w) * .018))
        segmentation[:border, :] = cv2.GC_BGD
        segmentation[-border:, :] = cv2.GC_BGD
        segmentation[:, :border] = cv2.GC_BGD
        segmentation[:, -border:] = cv2.GC_BGD
        yy, xx = np.ogrid[:h, :w]
        head = ((xx - w * .5) / (w * .31)) ** 2 + ((yy - h * .42) / (h * .40)) ** 2 <= 1
        torso = (yy > h * .72) & (xx > w * .12) & (xx < w * .88)
        segmentation[head | torso] = cv2.GC_PR_FGD
        face_core = ((xx - w * .5) / (w * .19)) ** 2 + ((yy - h * .43) / (h * .25)) ** 2 <= 1
        segmentation[face_core] = cv2.GC_FGD
        shoulder_half_width = w * (.24 + np.clip(yy / h - .70, 0, .30) * .85)
        shoulders = (yy > h * .72) & (np.abs(xx - w * .5) < shoulder_half_width)
        segmentation[shoulders] = cv2.GC_PR_FGD
        segmentation[int(h * .93):, int(w * .03):int(w * .97)] = cv2.GC_FGD
        background_model = np.zeros((1, 65), np.float64)
        foreground_model = np.zeros((1, 65), np.float64)
        try:
            cv2.grabCut(bgr, segmentation, None, background_model, foreground_model, 7, cv2.GC_INIT_WITH_MASK)
        except cv2.error:
            return image
        foreground = np.where((segmentation == cv2.GC_FGD) | (segmentation == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        # Keep only meaningful foreground components; this removes isolated background artifacts.
        count, labels, stats, _ = cv2.connectedComponentsWithStats((foreground > 0).astype(np.uint8), 8)
        kept = np.zeros_like(foreground)
        minimum = max(40, int(h * w * .002))
        for label in range(1, count):
            if stats[label, cv2.CC_STAT_AREA] >= minimum:
                kept[labels == label] = 255
        kept = cv2.morphologyEx(kept, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        kept = cv2.GaussianBlur(kept, (0, 0), max(1.0, min(h, w) * .0025))
        rgba[:, :, 3] = np.minimum(rgba[:, :, 3], kept)
        return Image.fromarray(rgba, "RGBA")


def _png_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _find_image(value):
    if isinstance(value, dict):
        inline = value.get("inlineData") or value.get("inline_data")
        if isinstance(inline, dict) and str(inline.get("mimeType", "")).startswith("image/"):
            return inline.get("data")
        for child in value.values():
            found = _find_image(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_image(child)
            if found:
                return found
    return None


class GeminiImageEditProvider(ImageEditProvider):
    """Generative image-to-image editing through Gemini's server-side API."""

    def __init__(self) -> None:
        self.api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def edit(self, edit: EditRequest) -> Image.Image:
        if not self.configured:
            raise ImageEditError("AI skin transfer is not configured. Set GEMINI_API_KEY on the server.")

        target = edit.target.convert("RGBA")
        original_alpha = target.getchannel("A")
        prompt = (
            "Edit the TARGET CHARACTER image using the REFERENCE CHARACTER and MASK. Generate a single finished "
            "image, not a diagram or collage. The white mask pixels identify the only areas that may become skin; "
            "black pixels must remain visually unchanged. Apply the reference's skin appearance with base color "
            f"{edit.tone_hex} ({edit.shade_name}). Create coherent highlights, midtones, shadows and texture as real "
            "image-to-image generation, never a flat overlay. Preserve the target character's exact identity, face, "
            "expression, anatomy, pose, line art, texture, hairstyle, clothes, accessories, composition, dimensions, "
            "transparent background and original art style. Do not recolor eyes, hair, clothing, background, linework "
            "or accessories. Prevent bleeding across mask edges. "
            f"Optional lighting: {edit.lighting_name}, color {edit.lighting_hex}, intensity {edit.lighting_intensity}%. "
            "Lighting may influence highlights, shadows and ambient bounce only; it must not replace the base skin tone."
        )
        parts = [{"text": prompt}]
        for label, image in (("TARGET", target), ("REFERENCE", edit.reference), ("MASK (white=skin, black=protected)", edit.mask)):
            parts.extend([
                {"text": label},
                {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(_png_bytes(image)).decode("ascii")}},
            ])
        payload = json.dumps({
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        }).encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1/models/{self.model}:generateContent"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=150) as response:
                result = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise ImageEditError(f"Image generation service rejected the edit ({exc.code}): {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise ImageEditError("Image generation timed out or is unavailable. Please retry.") from exc
        encoded = _find_image(result)
        if not encoded:
            raise ImageEditError("The image model returned no edited image. Try a clearer mask or reference.")
        generated = Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGBA")
        if generated.size != target.size:
            generated = generated.resize(target.size, Image.Resampling.LANCZOS)
        # The model creates pixels, but the source alpha is authoritative for export transparency.
        generated.putalpha(original_alpha)
        return generated


def get_image_edit_provider() -> ImageEditProvider:
    provider = os.environ.get("IMAGE_EDIT_PROVIDER", "local").lower()
    if provider == "local":
        return LocalStableDiffusionEditProvider()
    if provider == "gemini":
        return GeminiImageEditProvider()
    raise ImageEditError(f"Unsupported IMAGE_EDIT_PROVIDER: {provider}")
