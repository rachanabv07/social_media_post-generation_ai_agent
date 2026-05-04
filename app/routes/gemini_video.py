from fastapi import APIRouter

from app.services.gemini_video_service import create_gemini_synced_video

router = APIRouter()


@router.post("/generate")
async def generate_gemini_video(data: dict):
    """
    Input:
    {
        "slides": [...],
        "image_paths": [...],
        "video_script": "..."
    }
    """

    slides = data["slides"]
    image_paths = data["image_paths"]
    video_script = data["video_script"]

    result = await create_gemini_synced_video(
        slides=slides,
        image_paths=image_paths,
        video_script=video_script,
    )

    return {
        "message": "Gemini video generated",
        **result,
    }
