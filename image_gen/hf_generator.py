import io
from typing import Tuple, Optional

class HFGenerator:
    """Generate images via HuggingFace Inference API using FLUX.1 Schnell."""
    
    MODEL = "black-forest-labs/FLUX.1-schnell"
    
    def generate(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 1024,
        seed: Optional[int] = None,
        api_token: Optional[str] = None
    ) -> Tuple[Optional[bytes], Optional[str]]:
        """Generate an image from a text prompt.
        
        Returns (png_bytes, None) on success or (None, error_message) on failure.
        """
        if not api_token:
            return None, "HuggingFace API token is required. Get one free at huggingface.co/settings/tokens"
        
        try:
            from huggingface_hub import InferenceClient
        except ImportError:
            return None, "huggingface_hub package is not installed. Run: pip install huggingface_hub"
        
        try:
            client = InferenceClient(api_key=api_token)
            
            kwargs = {
                "prompt": prompt,
                "model": self.MODEL,
                "width": width,
                "height": height,
            }
            if seed is not None:
                kwargs["seed"] = seed
            
            image = client.text_to_image(**kwargs)
            
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            return buf.getvalue(), None
            
        except Exception as e:
            error_msg = str(e)
            if "401" in error_msg or "unauthorized" in error_msg.lower():
                return None, "Invalid API token. Check your token at huggingface.co/settings/tokens"
            elif "429" in error_msg or "rate" in error_msg.lower():
                return None, "Rate limit exceeded. Wait a moment and try again, or use the free tier limits."
            elif "503" in error_msg or "unavailable" in error_msg.lower():
                return None, "Model is currently loading or unavailable. Try again in 30 seconds."
            else:
                return None, f"Generation failed: {error_msg}"
