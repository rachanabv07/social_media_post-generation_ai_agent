import os
import json
import base64
from typing import List, Dict
import requests

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

OUTPUT_DIR = "outputs/slides"


def generate_carousel_images(data: List[Dict]) -> List[str]:
    """
    Generate images for all slides and save locally
    Returns list of file paths
    """

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    saved_images = []
    slide_counter = 0

    for item in data:
        slides = item.get("slides", [])

        for slide in slides:
            slide_counter += 1

            prompt = _build_prompt(slide)

            image_bytes = _generate_image(prompt)

            file_path = os.path.join(
                OUTPUT_DIR, f"slide_{slide_counter}.png"
            )

            with open(file_path, "wb") as f:
                f.write(image_bytes)

            saved_images.append(file_path)

    return saved_images


def _build_prompt(slide: Dict) -> str:
    title = slide.get("title", "")
    content = slide.get("content", "")
    visual_hint = slide.get("visual_hint", "")

    return f"""
Create a high-quality 9:16 vertical image for a LinkedIn carousel slide.

### Context
Title: "{title}"
Message: {content}
Visual hint: {visual_hint}

### STRICT TEXT RULE
Include ONLY the title and message in the image.
Do NOT add extra text.

### Style & Theme
Modern SaaS / B2B design
Minimal, clean UI
Soft gradients
Professional typography
Do NOT add extra text.

### Layout
9:16 aspect ratio
Clear hierarchy
Do NOT add extra text.
Readable text placement


### Quality
High resolution
No blur, no distortion
"""


def _generate_image(prompt: str) -> bytes:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is not set")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": "bytedance-seed/seedream-4.5",
        "aspect_ratio": "9:16",
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "modalities": ["image"]
    }

    response = requests.post(
        OPENROUTER_URL,
        headers=headers,
        data=json.dumps(payload),
        timeout=60
    )

    response.raise_for_status()
    result = response.json()

    try:
        image_url = result["choices"][0]["message"]["images"][0]["image_url"]["url"]
        _, encoded = image_url.split(",", 1)
        return base64.b64decode(encoded)
    except Exception:
        raise Exception("Failed to parse image response")
