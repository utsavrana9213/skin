import cv2
import numpy as np
from PIL import Image
from PIL.ExifTags import TAGS
import io
from typing import Dict, Any, Tuple

class QualityAnalyzer:
    """Automated image quality assessment for AI-generated images."""
    
    def analyze(self, image_bytes: bytes) -> Dict[str, Any]:
        """Run full quality analysis on an image. Returns a comprehensive report dict."""
        # Decode image
        arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return {"error": "Could not decode image"}
        
        pil_img = Image.open(io.BytesIO(image_bytes))
        
        scores = {}
        scores["resolution"] = self._check_resolution(img)
        scores["sharpness"] = self._check_sharpness(img)
        scores["color_quality"] = self._check_color_quality(img)
        scores["noise"] = self._check_noise(img)
        scores["artifacts"] = self._check_artifacts(img)
        
        metadata = self._extract_metadata(pil_img, image_bytes)
        
        technical_total = sum(s["score"] for s in scores.values())
        max_score = 25  # 5 criteria × 5 points each
        
        return {
            "scores": scores,
            "technical_total": technical_total,
            "technical_max": max_score,
            "overall_total": technical_total,  # compositional is manual
            "overall_max": 50,
            "grade": self._grade(technical_total),
            "dimensions": {"width": img.shape[1], "height": img.shape[0]},
            "file_size_kb": round(len(image_bytes) / 1024, 1),
            "metadata": metadata
        }
    
    def _check_resolution(self, img: np.ndarray) -> Dict[str, Any]:
        h, w = img.shape[:2]
        min_dim = min(h, w)
        if min_dim >= 2048:
            score = 5
        elif min_dim >= 1024:
            score = 4
        elif min_dim >= 768:
            score = 3
        elif min_dim >= 512:
            score = 2
        else:
            score = 1
        return {
            "score": score,
            "label": "Resolution",
            "detail": f"{w}×{h} px (min side: {min_dim}px)",
            "pass": min_dim >= 1024
        }
    
    def _check_sharpness(self, img: np.ndarray) -> Dict[str, Any]:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        if laplacian_var >= 500:
            score = 5
        elif laplacian_var >= 200:
            score = 4
        elif laplacian_var >= 100:
            score = 3
        elif laplacian_var >= 50:
            score = 2
        else:
            score = 1
        return {
            "score": score,
            "label": "Sharpness",
            "detail": f"Laplacian variance: {laplacian_var:.1f}",
            "pass": laplacian_var >= 100
        }
    
    def _check_color_quality(self, img: np.ndarray) -> Dict[str, Any]:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        saturation = hsv[:, :, 1]
        mean_sat = float(np.mean(saturation))
        std_sat = float(np.std(saturation))
        # Good images have moderate saturation with decent variation
        if 40 <= mean_sat <= 180 and std_sat > 30:
            score = 5
        elif 30 <= mean_sat <= 200 and std_sat > 20:
            score = 4
        elif 20 <= mean_sat <= 220:
            score = 3
        elif mean_sat > 10:
            score = 2
        else:
            score = 1
        return {
            "score": score,
            "label": "Color Quality",
            "detail": f"Mean saturation: {mean_sat:.1f}, Std: {std_sat:.1f}",
            "pass": score >= 3
        }
    
    def _check_noise(self, img: np.ndarray) -> Dict[str, Any]:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float64)
        # Estimate noise using median absolute deviation of Laplacian
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        noise_estimate = np.median(np.abs(laplacian)) * 1.4826
        if noise_estimate < 5:
            score = 5
        elif noise_estimate < 10:
            score = 4
        elif noise_estimate < 20:
            score = 3
        elif noise_estimate < 40:
            score = 2
        else:
            score = 1
        return {
            "score": score,
            "label": "Noise Level",
            "detail": f"Estimated noise: {noise_estimate:.1f}",
            "pass": noise_estimate < 20
        }
    
    def _check_artifacts(self, img: np.ndarray) -> Dict[str, Any]:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        # Edge coherence check using Canny
        edges = cv2.Canny(gray, 50, 150)
        edge_density = float(np.mean(edges > 0))
        # Check for unusual color patches (potential AI artifacts)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        h_std = float(np.std(hsv[:, :, 0]))
        # Well-composed images have moderate edge density
        if 0.02 <= edge_density <= 0.25 and h_std > 15:
            score = 5
        elif 0.01 <= edge_density <= 0.35:
            score = 4
        elif edge_density <= 0.45:
            score = 3
        elif edge_density <= 0.55:
            score = 2
        else:
            score = 1
        return {
            "score": score,
            "label": "Artifact Check",
            "detail": f"Edge density: {edge_density:.3f}, Hue std: {h_std:.1f}",
            "pass": score >= 3
        }
    
    def _extract_metadata(self, pil_img: Image.Image, raw_bytes: bytes) -> Dict[str, Any]:
        meta = {
            "format": pil_img.format or "Unknown",
            "mode": pil_img.mode,
            "has_exif": False,
            "watermark_indicators": [],
            "exif_data": {}
        }
        try:
            exif_data = pil_img._getexif()
            if exif_data:
                meta["has_exif"] = True
                for tag_id, value in exif_data.items():
                    tag_name = TAGS.get(tag_id, str(tag_id))
                    if isinstance(value, bytes):
                        value = value.decode("utf-8", errors="replace")[:100]
                    elif not isinstance(value, (str, int, float)):
                        value = str(value)[:100]
                    meta["exif_data"][tag_name] = value
                    # Check for known watermark indicators
                    val_lower = str(value).lower()
                    if any(kw in val_lower for kw in ["c2pa", "synthid", "watermark", "dall-e", "midjourney", "stable diffusion", "ai generated"]):
                        meta["watermark_indicators"].append(f"{tag_name}: {value}")
        except Exception:
            pass
        
        # Check for C2PA in raw bytes
        raw_str = raw_bytes[:4096].decode("latin-1", errors="replace").lower()
        if "c2pa" in raw_str:
            meta["watermark_indicators"].append("C2PA provenance metadata detected in file header")
        if "synthid" in raw_str:
            meta["watermark_indicators"].append("SynthID watermark detected in file header")
        
        return meta
    
    def _grade(self, technical_total: int) -> Dict[str, str]:
        if technical_total >= 20:
            return {"level": "production", "label": "Production Quality", "color": "#087f7a"}
        elif technical_total >= 15:
            return {"level": "draft", "label": "Draft Quality", "color": "#c59649"}
        else:
            return {"level": "fail", "label": "Below Standard", "color": "#bd5b47"}
