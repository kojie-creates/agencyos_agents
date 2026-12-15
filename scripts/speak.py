"""Speak text from stdin in Kojie's voice. Usage: echo hi | python speak.py"""

import os
import re
import sys

MAX_CHARS = 600  # caps ElevenLabs credit use per reply


def clean(text: str) -> str:
    text = re.sub(r"```.*?```", " Code omitted. ", text, flags=re.S)
    text = re.sub(r"^\s*\|.*$", "", text, flags=re.M)  # tables
    text = re.sub(r"[*_`#>]+", "", text)
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


def speak(text: str) -> None:
    text = clean(text)
    if not text:
        return

    from dotenv import load_dotenv
    from elevenlabs import VoiceSettings
    from elevenlabs.client import ElevenLabs
    from elevenlabs.play import play

    load_dotenv()
    # Kojie voice: 6d7aC7it7gEDGZJmTrhq
    # Harry: H538pP1BbhodCGiYVMKD
    # Eddie: VsQmyFHffusQDewmHB5v
    client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
    play(
        client.text_to_speech.convert(
            text=text,
            voice_id="6d7aC7it7gEDGZJmTrhq",  # Kojie
            model_id="eleven_v4",
            output_format="mp3_44100_128",
            voice_settings=VoiceSettings(
                stability=0.75,
                similarity_boost=0.8,
                style=0.0,
                use_speaker_boost=True,
                speed=1.0,
            ),
        )
    )


if __name__ == "__main__":
    speak(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
