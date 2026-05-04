from fastapi import APIRouter

from app.services.tts_service import generate_full_audio
from app.services.video_service import create_synced_video

router = APIRouter()


@router.post("/generate")
def generate_video(data: dict):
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

    # Step 1: Generate audio
    audio_path = generate_full_audio(video_script)

    # Step 2: Create video
    video_path = create_synced_video(
        slides,
        image_paths,
        audio_path
    )

    return {
        "message": "Video generated",
        "video_path": video_path
    }
