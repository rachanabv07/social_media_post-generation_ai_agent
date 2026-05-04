from gtts import gTTS
import os
import re

OUTPUT_DIR = "outputs/audio"

def generate_full_audio(script: str, filename: str = "full_audio") -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    path = os.path.join(OUTPUT_DIR, f"{filename}.mp3")

    cleaned_script = _prepare_tts_script(script)
    tts = gTTS(
        text=cleaned_script,
        lang=os.getenv("GTTS_LANG", "en"),
        tld=os.getenv("GTTS_TLD", "com"),
        slow=False,
    )
    tts.save(path)

    return path


def _prepare_tts_script(script: str) -> str:
    text = re.sub(r"\s+", " ", script).strip()
    text = re.sub(r"\s*-\s*", ", ", text)
    text = re.sub(r"\s*:\s*", ". ", text)
    text = re.sub(r"\s{2,}", " ", text)

    if text and text[-1] not in ".!?":
        text += "."

    return text
