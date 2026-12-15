import os

from dotenv import load_dotenv
from elevenlabs import VoiceSettings
from elevenlabs.client import ElevenLabs
from elevenlabs.play import play

load_dotenv()

elevenlabs = ElevenLabs(
    api_key=os.getenv("ELEVENLABS_API_KEY"),
)

audio = elevenlabs.text_to_speech.convert(
    text="Acknowledged. Confirming text to speech works with my voice. Kojie's voice...",
    voice_id="6d7aC7it7gEDGZJmTrhq",  # "Kojie" - browse voices at elevenlabs.io/app/voice-library
    model_id="eleven_v4",
    output_format="mp3_44100_128",
    voice_settings=VoiceSettings(
        stability=0.0,
        similarity_boost=1.0,
        style=0.0,
        use_speaker_boost=True,
        speed=0.90,
    ),
)

play(audio)


# import os
# from typing import IO
# from io import BytesIO
# from dotenv import load_dotenv
# from elevenlabs import VoiceSettings
# from elevenlabs.client import ElevenLabs

# load_dotenv()
# ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
# elevenlabs = ElevenLabs(
#     api_key=ELEVENLABS_API_KEY,
# )


# def text_to_speech_stream(text: str) -> IO[bytes]:
#     # Perform the text-to-speech conversion
#     response = elevenlabs.text_to_speech.stream(
#         voice_id="6d7aC7it7gEDGZJmTrhq",  # Adam pre-made voice
#         output_format="mp3_22050_32",
#         text=text,
#         model_id="eleven_multilingual_v2",
#         # Optional voice settings that allow you to customize the output
#         voice_settings=VoiceSettings(
#             stability=0.0,
#             similarity_boost=1.0,
#             style=0.0,
#             use_speaker_boost=True,
#             speed=1.0,
#         ),
#     )
#     # Create a BytesIO object to hold the audio data in memory
#     audio_stream = BytesIO()
#     # Write each chunk of audio data to the stream
#     for chunk in response:
#         if chunk:
#             audio_stream.write(chunk)
#     # Reset stream position to the beginning
#     audio_stream.seek(0)
#     # Return the stream for further use
#     return audio_stream


# text_to_speech_stream(
#     "Hello and Good Afternoon. It's 3:33PM here on the West Coast. I'm your host Kojie..."
# )
