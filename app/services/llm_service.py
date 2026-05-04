import httpx
import os
from typing import Dict, Any

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


async def generate_structured_content(chunk: str) -> Dict[str, Any]:
    """
    Generate structured carousel + video script from chunk
    """
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is not set")

    prompt = f"""
You are a LinkedIn content expert and video script writer.

Convert the blog content into structured JSON.

Rules:
- Extract only high-value insights
- Keep content concise and engaging
- Each slide:
  - title: short and catchy
  - content: max 2-3 lines
  - visual_hint: describe what image/design should be shown

- video_script:
  - Natural narration
  - Conversational tone
  - Should flow like a short LinkedIn video

STRICT OUTPUT FORMAT:
{{
  "slides": [
    {{
      "title": "string",
      "content": "string",
      "visual_hint": "string"
    }}
  ],
  "video_script": "string"
}}

Return ONLY JSON. No explanation.

Content:
\"\"\"
{chunk}
\"\"\"
"""

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": "x-ai/grok-4.3",  # later swap to cheaper + stable model
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
    }

    async with httpx.AsyncClient(timeout=40) as client:
        response = await client.post(OPENROUTER_URL, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()

    content = data["choices"][0]["message"]["content"]

    return _safe_parse_json(content)


def _safe_parse_json(text: str):
    import json
    try:
        return json.loads(text)
    except Exception:
        return {
            "slides": [],
            "video_script": ""
        }
