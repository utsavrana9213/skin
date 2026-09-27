import io
import os
import base64
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from PIL import Image

from app import app
from image_edit_provider import EditRequest, GeminiImageEditProvider, ImageEditError, LocalStableDiffusionEditProvider
from skin_processor import extract_single_portrait_panel, feather_mask_inward


def image_file(color=(174, 116, 78, 255), size=(32, 32)):
    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, "PNG")
    buffer.seek(0)
    return buffer


class SkinWorkflowTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_analysis_returns_editable_color_without_sensitive_labels(self):
        response = self.client.post("/api/skin/analyze", data={"reference": (image_file(), "reference.png")})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertRegex(payload["tone"], r"^#[0-9a-f]{6}$")
        self.assertEqual(len(payload["rgb"]), 3)
        self.assertEqual(payload["label"], "Automatically estimated")

    def test_upload_rejects_spoofed_image(self):
        response = self.client.post("/api/skin/analyze", data={"reference": (io.BytesIO(b"not an image"), "fake.png")})
        self.assertEqual(response.status_code, 400)
        self.assertIn("genuine JPG", response.get_json()["error"])

    def test_provider_requires_server_side_key(self):
        old = os.environ.pop("GEMINI_API_KEY", None)
        try:
            provider = GeminiImageEditProvider()
            image = Image.new("RGBA", (8, 8), "white")
            with self.assertRaises(ImageEditError):
                provider.edit(EditRequest(image, image, image.convert("L"), "#a86b43", "Neutral", "Neutral studio", "#ffffff", 0))
        finally:
            if old is not None:
                os.environ["GEMINI_API_KEY"] = old

    def test_none_style_edits_uploaded_inspiration_with_local_provider(self):
        class FakeLocalProvider:
            def edit(self, edit):
                self.edit = edit
                return edit.target

        with patch("app.get_image_edit_provider", return_value=FakeLocalProvider()):
            response = self.client.post("/api/generate-character", data={
                "style": "None — edit inspiration image",
                "skin_tone": "#c07a55",
                "reference": (image_file((174, 116, 78, 255), (96, 96)), "inspiration.png"),
            })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["image"].startswith("data:image/png;base64,"))

    def test_local_skin_moves_toward_tone_without_destroying_luminance(self):
        generated = Image.new("RGBA", (20, 20), (180, 130, 90, 255))
        mask = Image.new("L", generated.size, 255)
        corrected = LocalStableDiffusionEditProvider._calibrate_tone(generated, generated, mask, "#7a5038")
        center = corrected.getpixel((10, 10))[:3]
        target = (122, 80, 56)
        original = (180, 130, 90)
        self.assertLess(sum(abs(a - b) for a, b in zip(center, target)),
                        sum(abs(a - b) for a, b in zip(original, target)))
        self.assertGreater(sum(center), sum(target))

    def test_generated_contact_sheet_is_reduced_to_one_full_frame(self):
        sheet = Image.new("RGB", (400, 500), "white")
        colors = ("#713f32", "#a8684a", "#d29a72", "#84503c")
        for index, (x0, y0) in enumerate(((0, 0), (200, 0), (0, 250), (200, 250))):
            panel = Image.new("RGB", (194, 244), colors[index])
            sheet.paste(panel, (x0, y0))
        result, extracted = extract_single_portrait_panel(sheet)
        self.assertTrue(extracted)
        self.assertEqual(result.size, sheet.size)
        # The result is one selected panel, not four differently colored quadrants.
        samples = [result.getpixel(point) for point in ((50, 50), (350, 50), (50, 450), (350, 450))]
        self.assertLess(max(sum(pixel) for pixel in samples) - min(sum(pixel) for pixel in samples), 20)

    def test_regular_single_image_is_not_cropped(self):
        image = Image.new("RGB", (400, 500), "#84503c")
        result, extracted = extract_single_portrait_panel(image)
        self.assertFalse(extracted)
        self.assertEqual(result.tobytes(), image.tobytes())

    def test_mask_feather_blends_inward_without_spreading_outside(self):
        mask = Image.new("L", (100, 100), 0)
        for y in range(20, 80):
            for x in range(20, 80):
                mask.putpixel((x, y), 255)
        feathered = feather_mask_inward(mask, .10)
        self.assertEqual(feathered.getpixel((19, 50)), 0)
        self.assertLess(feathered.getpixel((20, 50)), 20)
        self.assertGreater(feathered.getpixel((25, 50)), 0)
        self.assertEqual(feathered.getpixel((50, 50)), 255)

    def test_styled_generation_uses_uploaded_image_as_img2img_source(self):
        commands = []

        def fake_run(command, **kwargs):
            commands.append(command)
            output_path = command[command.index("--output") + 1]
            Image.new("RGB", (512, 512), "#80553f").save(output_path, "PNG")
            return SimpleNamespace(returncode=0, stderr="", stdout="")

        with patch("app.subprocess.run", side_effect=fake_run):
            response = self.client.post("/api/generate-character", data={
                "style": "Cute Anime", "skin_tone": "#bd7d51", "populations": "A, B",
                "reference": (image_file((70, 48, 40, 255), (160, 200)), "inspiration.png"),
            })
        self.assertEqual(response.status_code, 200)
        self.assertIn("--init-img", commands[0])
        self.assertIn("--strength", commands[0])

    def test_professional_photo_preserves_pixels_outside_manual_skin_mask(self):
        source = Image.new("RGBA", (96, 96), (72, 48, 40, 255))
        source.putpixel((85, 85), (10, 180, 220, 255))
        source_file = io.BytesIO(); source.save(source_file, "PNG"); source_file.seek(0)
        mask = Image.new("L", source.size, 0)
        for y in range(12, 72):
            for x in range(12, 72):
                mask.putpixel((x, y), 255)
        mask_file = io.BytesIO(); mask.save(mask_file, "PNG"); mask_file.seek(0)
        captured = []

        def fake_local_edit(edit):
            captured.append(edit)
            # The real provider composites generated pixels through this mask; mimic
            # that contract while keeping this endpoint test fast.
            generated = Image.new("RGBA", edit.target.size, (216, 161, 113, 255))
            return Image.composite(generated, edit.target, edit.mask)

        with patch("app.LocalStableDiffusionEditProvider.edit", side_effect=fake_local_edit):
            response = self.client.post("/api/generate-character", data={
                "style": "Professional Photo", "skin_tone": "#d8a171",
                "reference": (source_file, "person.png"), "skin_mask": (mask_file, "mask.png"),
            })
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["identity_preserved"])
        self.assertTrue(payload["local_ai_generated"])
        self.assertFalse(captured[0].preserve_exact)
        result = Image.open(io.BytesIO(base64.b64decode(payload["image"].split(",", 1)[1]))).convert("RGBA")
        self.assertEqual(result.getpixel((85, 85)), source.getpixel((85, 85)))


if __name__ == "__main__":
    unittest.main()
