import asyncio
import math
import os
import re
import tempfile
from datetime import datetime
from typing import Dict, List, Optional

import httpx
from moviepy.editor import AudioFileClip, VideoFileClip

from app.services.tts_service import generate_full_audio
from app.services.video_service import merge_audio, merge_videos_smoothly, retime_video

OPENROUTER_VIDEO_URL = "https://openrouter.ai/api/v1/videos"
OPENROUTER_VIDEO_MODEL = "google/veo-3.1-lite"
OUTPUT_DIR = "outputs/gemini_videos"
POLL_INTERVAL_SECONDS = 15
MAX_POLL_ATTEMPTS = 40
CLIP_DURATION_SECONDS = 8
MERGE_TRANSITION_SECONDS = 0.4


async def create_gemini_synced_video(
    slides: List[Dict],
    image_paths: List[str],
    video_script: str,
    output_name: Optional[str] = None,
) -> Dict[str, str]:
    if not slides:
        raise ValueError("slides cannot be empty")
    if not video_script.strip():
        raise ValueError("video_script cannot be empty")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    file_stem = output_name or f"gemini_video_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    scene_specs = _build_scene_specs(slides, image_paths, video_script)

    async with httpx.AsyncClient(timeout=120) as client:
        with tempfile.TemporaryDirectory() as tmpdir:
            segment_paths = []
            scene_timings = []
            total_duration = 0.0

            for index, scene in enumerate(scene_specs):
                generated_clip_path = os.path.join(tmpdir, f"veo_clip_{index:03d}.mp4")

                job = await _submit_video_job(client, scene)
                await _wait_for_job_completion(client, job["id"])
                await _download_video_content(client, job["id"], generated_clip_path)

                generated_duration = _get_video_duration(generated_clip_path)
                scene_start = max(0.0, total_duration - (MERGE_TRANSITION_SECONDS if scene_timings else 0.0))
                segment_paths.append(generated_clip_path)
                scene_timings.append(
                    {
                        # "text": scene["subtitle_text"],
                        "start": scene_start,
                        "end": scene_start + generated_duration,
                    }
                )
                total_duration = scene_start + generated_duration

            merged_path = os.path.join(tmpdir, f"{file_stem}_with_audio.mp4")
            smooth_video_path = os.path.join(tmpdir, f"{file_stem}_smooth.mp4")
            retimed_video_path = os.path.join(tmpdir, f"{file_stem}_retimed.mp4")
            audio_path = generate_full_audio(video_script, filename=f"{file_stem}_narration")
            subtitle_path = os.path.join(OUTPUT_DIR, f"{file_stem}.srt")
            final_path = os.path.join(OUTPUT_DIR, f"{file_stem}.mp4")

            merge_videos_smoothly(
                segment_paths,
                smooth_video_path,
                transition_duration=MERGE_TRANSITION_SECONDS,
            )
            visual_duration = _get_video_duration(smooth_video_path)
            audio_duration = _get_audio_duration(audio_path)
            retime_video(
                smooth_video_path,
                retimed_video_path,
                visual_duration,
                audio_duration,
            )
            merge_audio(retimed_video_path, audio_path, merged_path)
            os.replace(merged_path, final_path)

    return {
        "video_path": final_path,
        "audio_path": audio_path,
        "audio_source": "gtts_full_narration",
    }


def _get_headers() -> Dict[str, str]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is not set")

    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


async def _submit_video_job(client: httpx.AsyncClient, scene: Dict) -> Dict:
    payload = {
        "model": OPENROUTER_VIDEO_MODEL,
        "prompt": scene["prompt"],
        "duration": scene["request_duration"],
        "generate_audio": False,
        "aspect_ratio": "9:16",
    }

    response = await client.post(OPENROUTER_VIDEO_URL, headers=_get_headers(), json=payload)
    if response.is_error:
        raise RuntimeError(
            f"OpenRouter video request failed with {response.status_code}: {response.text}"
        )
    return response.json()


async def _wait_for_job_completion(client: httpx.AsyncClient, job_id: str) -> Dict:
    polling_url = f"{OPENROUTER_VIDEO_URL}/{job_id}"

    for _ in range(MAX_POLL_ATTEMPTS):
        response = await client.get(polling_url, headers=_get_headers())
        response.raise_for_status()
        payload = response.json()
        status = payload.get("status")

        if status == "completed":
            return payload
        if status == "failed":
            raise RuntimeError(payload.get("error") or f"Video generation failed for job {job_id}")

        await asyncio.sleep(POLL_INTERVAL_SECONDS)

    raise TimeoutError(f"Timed out waiting for video job {job_id}")


async def _download_video_content(client: httpx.AsyncClient, job_id: str, output_path: str) -> None:
    download_url = f"{OPENROUTER_VIDEO_URL}/{job_id}/content"

    async with client.stream("GET", download_url, headers=_get_headers()) as response:
        response.raise_for_status()
        with open(output_path, "wb") as file_obj:
            async for chunk in response.aiter_bytes():
                file_obj.write(chunk)


def _build_scene_specs(slides: List[Dict], image_paths: List[str], video_script: str) -> List[Dict]:
    del image_paths

    script_chunks = _chunk_script_for_subtitles(video_script, max_words=18)
    slide_word_counts = [max(len(slide.get("content", "").split()), 1) for slide in slides]
    total_slide_words = sum(slide_word_counts)
    total_script_words = sum(max(len(chunk.split()), 1) for chunk in script_chunks) or 1
    scenes: List[Dict] = []
    chunk_cursor = 0

    for index, slide in enumerate(slides):
        slide_ratio = slide_word_counts[index] / total_slide_words if total_slide_words else 1 / len(slides)
        target_scene_count = max(1, round((slide_ratio * total_script_words) / 18))
        assigned_chunks, chunk_cursor = _take_script_chunks(script_chunks, chunk_cursor, target_scene_count)

        if not assigned_chunks:
            assigned_chunks = _chunk_slide_text(slide, 1)

        for chunk_index, chunk_text in enumerate(assigned_chunks):
            scene_prompt = _build_scene_prompt(slide, chunk_text, chunk_index + 1, len(assigned_chunks))
            scenes.append(
                {
                    "prompt": scene_prompt,
                    "request_duration": CLIP_DURATION_SECONDS,
                    "subtitle_text": chunk_text,
                }
            )

    if chunk_cursor < len(script_chunks):
        remaining_text = " ".join(script_chunks[chunk_cursor:])
        if scenes:
            scenes[-1]["subtitle_text"] = f"{scenes[-1]['subtitle_text']} {remaining_text}".strip()
            scenes[-1]["prompt"] = f"{scenes[-1]['prompt']} Continue and finish with this narration: \"{remaining_text}\"."
        else:
            scenes.append(
                {
                    "prompt": (
                        "Create a polished vertical short-form video shot for LinkedIn. "
                        "Generate synced spoken narration and natural background audio. "
                        f'Narration line: "{remaining_text}".'
                    ),
                    "request_duration": CLIP_DURATION_SECONDS,
                    # "subtitle_text": remaining_text,
                }
            )

    return scenes


def _build_scene_prompt(slide: Dict, chunk_text: str, chunk_number: int, total_chunks: int) -> str:
    title = slide.get("title", "").strip()
    visual_hint = slide.get("visual_hint", "").strip()
    content = slide.get("content", "").strip()

    return (
        "Create a polished vertical short-form video shot for LinkedIn. "
        "Keep the scene visually grounded, professional, and realistic. "
        "Use only motion graphics, product-style visuals, icons, shapes, charts, interfaces, objects, and environmental elements. "
        "Do not show humans, faces, portraits, body parts, silhouettes, crowds, characters, or person-like figures. "
        "No on-screen text, captions, watermarks, logos, or UI mockups. "
        "Smooth camera movement, subtle subject motion, clean composition, and clear focal point. "
        "Design the motion to feel like part of one continuous video when stitched with adjacent scenes. "
        "Use transitions and movement that can blend smoothly into the next clip. "
        "This video clip should be silent. "
        "Use this narration line only as the semantic guide for the visuals. "
        f"Slide title: {title}. "
        f"Slide message: {content}. "
        f'Narration line: "{chunk_text}". '
        f"Visual direction: {visual_hint or 'Modern business storytelling with less motion.'} "
        f"This is scene {chunk_number} of {total_chunks} for the slide."
    )


def _chunk_slide_text(slide: Dict, scene_count: int) -> List[str]:
    source_text = slide.get("content") or slide.get("title") or "Business concept visual"
    words = source_text.split()
    chunk_size = max(1, math.ceil(len(words) / scene_count))

    chunks = []
    for start in range(0, len(words), chunk_size):
        chunks.append(" ".join(words[start:start + chunk_size]))

    return chunks or [source_text]


def _write_srt(scene_timings: List[Dict[str, float]], output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as subtitle_file:
        for index, item in enumerate(scene_timings, start=1):
            subtitle_file.write(f"{index}\n")
            subtitle_file.write(
                f"{_format_srt_timestamp(item['start'])} --> {_format_srt_timestamp(item['end'])}\n"
            )
            subtitle_file.write(f"{item['text']}\n\n")


def _scale_scene_timings(
    scene_timings: List[Dict[str, float]],
    audio_duration: float,
    visual_duration: float,
) -> List[Dict[str, float]]:
    if visual_duration <= 0:
        return scene_timings

    scale = audio_duration / visual_duration
    scaled = []
    for item in scene_timings:
        scaled.append(
            {
                "text": item["text"],
                "start": item["start"] * scale,
                "end": item["end"] * scale,
            }
        )
    return scaled


def _chunk_script_for_subtitles(script: str, max_words: int = 8) -> List[str]:
    sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+", script.strip()) if item.strip()]
    chunks: List[str] = []

    for sentence in sentences:
        words = sentence.split()
        if len(words) <= max_words:
            chunks.append(sentence)
            continue

        for start in range(0, len(words), max_words):
            chunks.append(" ".join(words[start:start + max_words]))

    return chunks


def _take_script_chunks(chunks: List[str], start_index: int, target_count: int) -> tuple[List[str], int]:
    collected: List[str] = []
    index = start_index

    while index < len(chunks) and len(collected) < target_count:
        chunk = chunks[index]
        collected.append(chunk)
        index += 1

    return collected, index


def _format_srt_timestamp(total_seconds: float) -> str:
    total_milliseconds = max(0, int(round(total_seconds * 1000)))
    hours, remainder = divmod(total_milliseconds, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def _get_audio_duration(audio_path: str) -> float:
    audio_clip = AudioFileClip(audio_path)
    duration = float(audio_clip.duration)
    audio_clip.close()
    return duration


def _get_video_duration(video_path: str) -> float:
    video_clip = VideoFileClip(video_path)
    duration = float(video_clip.duration)
    video_clip.close()
    return duration
