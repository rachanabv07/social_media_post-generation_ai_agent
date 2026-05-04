import os
import textwrap
import subprocess
import tempfile

from moviepy.config import get_setting
from moviepy.editor import AudioFileClip, VideoFileClip
from PIL import Image, ImageDraw, ImageFont


if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS


OUTPUT_DIR = "outputs/videos"
FFMPEG_BINARY = get_setting("FFMPEG_BINARY")


def create_text_image(text, width=900, fontsize=48, fill="white", font_path=None, padding=20):
    try:
        font = ImageFont.truetype(font_path or "arial.ttf", fontsize)
    except OSError:
        font = ImageFont.load_default()

    wrapper = textwrap.TextWrapper(width=40)
    lines = wrapper.wrap(text)
    line_spacing = int(font.size * 0.2) if hasattr(font, "size") else 4

    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    line_sizes = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        width_line = bbox[2] - bbox[0]
        height_line = bbox[3] - bbox[1]
        line_sizes.append((width_line, height_line))

    max_line_width = max((w for w, h in line_sizes), default=0)
    total_height = sum(h for w, h in line_sizes) + line_spacing * (len(line_sizes) - 1)

    img_width = min(width, max_line_width + padding * 2)
    img_height = total_height + padding * 2
    img = Image.new("RGBA", (img_width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    y = padding
    for idx, line in enumerate(lines):
        line_width, line_height = line_sizes[idx]
        x = (img_width - line_width) / 2
        draw.text((x, y), line, font=font, fill=fill)
        y += line_height + line_spacing

    return img


def ensure_even_dimensions(width, height):
    if width % 2:
        width += 1
    if height % 2:
        height += 1
    return width, height


def prepare_slide_image(image_path, text, output_path, target_height=1280):
    image = Image.open(image_path).convert("RGB")
    width, height = image.size
    new_height = target_height
    new_width = max(2, int(width * new_height / height))
    new_width, new_height = ensure_even_dimensions(new_width, new_height)
    image = image.resize((new_width, new_height), Image.ANTIALIAS)

    subtitle_img = create_text_image(
        text,
        width=min(900, new_width - 60),
        fontsize=48,
        fill="white"
    )

    overlay = Image.new("RGBA", (new_width, new_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    subtitle_x = (new_width - subtitle_img.width) // 2
    subtitle_y = new_height - subtitle_img.height - 50
    rect_margin = 20
    rect_left = max(0, subtitle_x - rect_margin)
    rect_top = max(0, subtitle_y - rect_margin)
    rect_right = min(new_width, subtitle_x + subtitle_img.width + rect_margin)
    rect_bottom = min(new_height, subtitle_y + subtitle_img.height + rect_margin)

    draw.rectangle(
        [rect_left, rect_top, rect_right, rect_bottom],
        fill=(0, 0, 0, 190)
    )
    overlay.paste(subtitle_img, (subtitle_x, subtitle_y), subtitle_img)

    combined = Image.alpha_composite(image.convert("RGBA"), overlay)
    combined.convert("RGB").save(output_path, format="PNG")


def run_ffmpeg(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg failed with code {result.returncode}\n"
            f"cmd: {' '.join(cmd)}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


def create_slide_video(image_path, output_path, duration):
    cmd = [
        FFMPEG_BINARY,
        "-y",
        "-loop",
        "1",
        "-i",
        image_path,
        "-c:v",
        "libx264",
        "-t",
        str(duration),
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-r",
        "24",
        "-an",
        output_path,
    ]
    run_ffmpeg(cmd)


def concat_videos(list_path, output_path):
    cmd = [
        FFMPEG_BINARY,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        list_path,
        "-c",
        "copy",
        output_path,
    ]
    run_ffmpeg(cmd)


def merge_audio(video_path, audio_path, output_path):
    cmd = [
        FFMPEG_BINARY,
        "-y",
        "-i",
        video_path,
        "-i",
        audio_path,
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        output_path,
    ]
    run_ffmpeg(cmd)


def retime_video(input_path, output_path, source_duration, target_duration):
    if source_duration <= 0 or target_duration <= 0:
        raise ValueError("Video durations must be greater than zero")

    speed_ratio = target_duration / source_duration
    cmd = [
        FFMPEG_BINARY,
        "-y",
        "-i",
        input_path,
        "-an",
        "-vf",
        f"setpts={speed_ratio}*PTS,scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-t",
        str(target_duration),
        "-r",
        "24",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        output_path,
    ]
    run_ffmpeg(cmd)


def burn_subtitles(video_path, subtitle_path, output_path):
    normalized_subtitle_path = subtitle_path.replace("\\", "/").replace(":", "\\:")
    subtitle_filter = (
        f"subtitles='{normalized_subtitle_path}':"
        "force_style='Alignment=2,MarginV=50,Fontsize=18,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        "BackColour=&H64000000,BorderStyle=3,Outline=1,Shadow=0'"
    )

    cmd = [
        FFMPEG_BINARY,
        "-y",
        "-i",
        video_path,
        "-vf",
        subtitle_filter,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-c:a",
        "copy",
        output_path,
    ]
    run_ffmpeg(cmd)


def merge_videos_smoothly(video_paths, output_path, transition_duration=0.4, fps=24):
    if not video_paths:
        raise ValueError("video_paths cannot be empty")

    target_fps = float(fps or 24)

    if len(video_paths) == 1:
        cmd = [
            FFMPEG_BINARY,
            "-y",
            "-i",
            video_paths[0],
            "-an",
            "-r",
            str(target_fps),
            "-pix_fmt",
            "yuv420p",
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v",
            "libx264",
            output_path,
        ]
        run_ffmpeg(cmd)
        return

    clip_durations = []
    for path in video_paths:
        clip = VideoFileClip(path)
        try:
            clip_durations.append(float(clip.duration))
        finally:
            clip.close()

    cmd = [FFMPEG_BINARY, "-y"]
    for path in video_paths:
        cmd.extend(["-i", path])

    filter_parts = []
    for index in range(len(video_paths)):
        filter_parts.append(
            f"[{index}:v]fps={target_fps},format=yuv420p,scale=trunc(iw/2)*2:trunc(ih/2)*2[v{index}]"
        )

    last_stream = "v0"
    elapsed = clip_durations[0]
    for index in range(1, len(video_paths)):
        offset = max(0.0, elapsed - transition_duration)
        output_stream = f"vx{index}"
        filter_parts.append(
            f"[{last_stream}][v{index}]xfade=transition=fade:duration={transition_duration}:offset={offset}[{output_stream}]"
        )
        last_stream = output_stream
        elapsed += clip_durations[index] - transition_duration

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            f"[{last_stream}]",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(target_fps),
            output_path,
        ]
    )
    run_ffmpeg(cmd)


def create_synced_video(
    slides,
    image_paths,
    audio_path,
    output_name="final_video.mp4"
):
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    audio = AudioFileClip(audio_path)
    total_audio_duration = audio.duration
    audio.close()

    word_counts = [len(slide["content"].split()) for slide in slides]
    total_words = sum(word_counts)
    durations = [
        max((wc / total_words) * total_audio_duration, 2)
        for wc in word_counts
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        segment_paths = []

        for i, slide in enumerate(slides):
            slide_image_path = os.path.join(tmpdir, f"slide_{i:03d}.png")
            segment_path = os.path.join(tmpdir, f"segment_{i:03d}.mp4")

            prepare_slide_image(
                image_paths[i],
                slide["content"],
                slide_image_path,
            )

            create_slide_video(slide_image_path, segment_path, durations[i])
            segment_paths.append(segment_path)

        list_path = os.path.join(tmpdir, "concat_list.txt")
        with open(list_path, "w", encoding="utf-8") as list_file:
            for path in segment_paths:
                normalized_path = path.replace("\\", "/")
                list_file.write(f"file '{normalized_path}'\n")

        temp_video_path = os.path.join(tmpdir, "concat.mp4")
        concat_videos(list_path, temp_video_path)

        output_path = os.path.join(OUTPUT_DIR, output_name)
        merge_audio(temp_video_path, audio_path, output_path)

    return output_path
