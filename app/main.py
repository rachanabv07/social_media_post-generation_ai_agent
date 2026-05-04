from fastapi import FastAPI
from dotenv import load_dotenv

load_dotenv()

from app.routes import carousel, gemini_video, video

app = FastAPI(title="AI Content Engine")

# Register routers
app.include_router(carousel.router, prefix="/carousel", tags=["Carousel"])
app.include_router(video.router, prefix="/video", tags=["Video"])
app.include_router(gemini_video.router, prefix="/gemini_video", tags=["Gemini Video"])


@app.get("/")
def root():
    return {"message": "AI Content Engine Running"}
