from fastapi import APIRouter
import json
import os
from app.services.blog_extractor import chunk_blog_data
from app.services.carousel_service import generate_carousel_images
from app.services.llm_service import generate_structured_content

router = APIRouter()
OUTPUT_DIR = "outputs/chunk_data"

@router.post("/generate")
async def generate_carousel(data: dict):
    """
    Input:
    {
            "title": "AI is everything",
            "content": "long blog content..."
        }
    """

   

    # Step 1: Extract blog
    chunks = chunk_blog_data(data)

    data = {"chunk": chunks}
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    file_path = os.path.join(
                OUTPUT_DIR, f"chunk_data.json"
            )

    # Correct way to write data
    with open(file_path, "w") as file:
        json.dump(data, file)

    # Step 2: LLM → slides
    all_results = []
    for chunk in chunks:
        result = await generate_structured_content(chunk)
        all_results.append(result)

    # Step 3: Generate images
    image_paths = generate_carousel_images(all_results)

    return {
        "message": "Carousel generated",
        "images": image_paths,
        "raw": all_results
    }
