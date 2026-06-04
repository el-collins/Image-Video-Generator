"""
YouTube Script → Chibi Illustrations
Usage:
  python generate_images.py script.txt     # read from file
  python generate_images.py               # paste script interactively
"""

import asyncio
import base64
import os
import re
import sys
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    print("Missing dependency. Run: pip install -r requirements.txt")
    sys.exit(1)

try:
    from google import genai
    from google.genai import types
except ImportError:
    print("Missing dependency. Run: pip install -r requirements.txt")
    sys.exit(1)

# ── Config ────────────────────────────────────────────────────────────────────

API_KEY = os.environ.get("API_KEY", "")
if not API_KEY:
    API_KEY = input("Paste your Google AI Studio API key: ").strip()

_SCRIPT_DIR = Path(__file__).parent
# OUTPUT_DIR is set after the script filename is known (see get_script_text)
OUTPUT_DIR: Path

# ── Mode ─────────────────────────────────────────────────────────────────────
# Set MODE=images or MODE=video in .env
MODE = os.environ.get("MODE", "images").strip().lower()
if MODE not in ("images", "video"):
    print(f"Unknown MODE '{MODE}'. Choose: images | video")
    sys.exit(1)

# ── Image models ──────────────────────────────────────────────────────────────
# Key          API model ID                        $/img   Notes
_IMAGE_MODELS = {
    "imagen_4_fast":   "imagen-4.0-fast-generate-001",  # $0.020 — cheapest, fast
    "imagen_3":        "imagen-3.0-generate-002",        # $0.030 — solid quality
    "nano_banana":     "gemini-2.5-flash-image",         # $0.039 — gen + editing
    "imagen_4":        "imagen-4.0-generate-001",        # $0.040 — high quality
    "imagen_4_ultra":  "imagen-4.0-ultra-generate-001",  # $0.060 — best quality
    "nano_banana_2":   "gemini-3.1-flash-image",         # $0.067 — gen + editing
    "nano_banana_pro": "gemini-3-pro-image",             # $0.134 — premium
}

# ── Video models ──────────────────────────────────────────────────────────────
# Pricing is per second of output (except Veo 2 which is flat per video)
# Key              API model ID                       720p     1080p    4K
_VIDEO_MODELS = {
    "veo_3_1_lite": "veo-3.1-lite-generate-preview",  # $0.05/s  $0.08/s  —
    "veo_3_1_fast": "veo-3.1-fast-generate-preview",  # $0.10/s  $0.12/s  $0.30/s
    "veo_2":        "veo-2.0-generate-001",            # $0.35/video (flat)
    "veo_3_1":      "veo-3.1-generate-preview",        # $0.40/s  $0.40/s  $0.60/s
}

# Gemini-based image models use generate_content; Imagen-based use generate_images
_GEMINI_MODELS = {"nano_banana", "nano_banana_2", "nano_banana_pro"}

VIDEO_RESOLUTION = os.environ.get("VIDEO_RESOLUTION", "720p").strip()

if MODE == "images":
    _MODELS = _IMAGE_MODELS
    _model_key = os.environ.get("IMAGE_MODEL", "imagen_4_fast").strip()
else:
    _MODELS = _VIDEO_MODELS
    _model_key = os.environ.get("VIDEO_MODEL", "veo_3_1_lite").strip()

if _model_key not in _MODELS:
    print(f"Unknown model '{_model_key}' for MODE={MODE}. Options:\n  " + "\n  ".join(_MODELS))
    sys.exit(1)
MODEL = _MODELS[_model_key]

TEXT_MODEL = "gemini-2.5-flash"

# ── Prompts ───────────────────────────────────────────────────────────────────

STYLE = (
    "Lofi chibi illustration. Flat pastel colors, simple clean outlines, no shading, no 3D. "
    "Chibi couple — man and woman — big round heads, small bodies, dot eyes, expressive faces. "
    "Soft warm pastel backgrounds. Wide 16:9 landscape frame. "
    "Setting should naturally fit the moment in the scene. "
    "Clean centered composition, breathing room around characters."
)

SCENE_SYSTEM = """\
You write scene descriptions for YouTube relationship video illustrations.
Given a script segment, describe ONE illustration that captures that exact moment.

- Always a chibi couple (man and woman)
- Match the emotion — what are they feeling, doing, or going through right now?
- Choose a setting that feels natural for the moment (bedroom, kitchen, hallway, cafe, etc.)
- Keep it visual and specific — one moment, one feeling, one place
- One sentence only, starting with "A cute chibi..."\
"""

# ── Script parsing ─────────────────────────────────────────────────────────────

def parse_script(text: str) -> list[tuple[str, str]]:
    """Return list of (timestamp, script_text) from a timestamped script."""
    matches = list(re.finditer(r"\((\d{1,2}:\d{2})\)", text))
    segments = []
    for i, match in enumerate(matches):
        ts = match.group(1)
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        segment_text = text[start:end].strip()
        if segment_text:
            segments.append((ts, segment_text))
    return segments


def ts_to_filename(ts: str) -> str:
    """'1:24' → '1-24'"""
    return ts.replace(":", "-")


def get_script_text() -> str:
    global OUTPUT_DIR
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        if not path.exists():
            print(f"File not found: {path}")
            sys.exit(1)
        # Create a folder named after the script file (without extension)
        OUTPUT_DIR = _SCRIPT_DIR / path.stem
        OUTPUT_DIR.mkdir(exist_ok=True)
        return path.read_text(encoding="utf-8")

    # Interactive paste — use a generic output folder
    OUTPUT_DIR = _SCRIPT_DIR / "output"
    OUTPUT_DIR.mkdir(exist_ok=True)
    print("Paste your script with timestamps below.")
    print("Press Enter twice when done.\n")
    lines, blanks = [], 0
    while True:
        line = input()
        if line == "":
            blanks += 1
            if blanks >= 2:
                break
        else:
            blanks = 0
        lines.append(line)
    return "\n".join(lines)

# ── Scene description generation ──────────────────────────────────────────────

def build_scene_descriptions(
    client: genai.Client, segments: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """
    Nano Banana 2 is a full Gemini LLM — it can read the script text directly,
    so we skip the extra text-model step and save quota.

    Imagen 3 is a pure image model that needs a pre-processed scene sentence,
    so we call the text model only when imagen_3 is selected.
    """
    if _model_key in _GEMINI_MODELS:
        # Gemini-based models are full LLMs — they read script text directly
        print(f"Step 1/2 — Skipped ({_model_key} reads script text directly)\n")
        return segments

    # Imagen models are pure image generators — need a pre-processed scene sentence
    print(f"Step 1/2 — Building {len(segments)} scene descriptions...\n")
    results = []
    for ts, text in segments:
        response = client.models.generate_content(
            model=TEXT_MODEL,
            contents=f"Script at {ts}:\n{text}",
            config=types.GenerateContentConfig(
                system_instruction=SCENE_SYSTEM,
                temperature=0.7,
            ),
        )
        scene = response.text.strip()
        print(f"  {ts} → {scene[:90]}{'...' if len(scene) > 90 else ''}")
        results.append((ts, scene))
    return results

# ── Generation ────────────────────────────────────────────────────────────────

def _call_nano_banana(client: genai.Client, prompt: str) -> bytes:
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
        ),
    )
    for part in response.candidates[0].content.parts:
        if part.inline_data and part.inline_data.mime_type.startswith("image/"):
            raw = part.inline_data.data
            return base64.b64decode(raw) if isinstance(raw, str) else raw
    raise ValueError("No image data in response")


def _call_imagen(client: genai.Client, prompt: str) -> bytes:
    response = client.models.generate_images(
        model=MODEL,
        prompt=prompt,
        config=types.GenerateImagesConfig(
            number_of_images=1,
            aspect_ratio="16:9",
            output_mime_type="image/png",
        ),
    )
    return response.generated_images[0].image.image_bytes


def _call_veo(client: genai.Client, prompt: str) -> bytes:
    operation = client.models.generate_videos(
        model=MODEL,
        prompt=prompt,
        config=types.GenerateVideosConfig(
            aspect_ratio="16:9",
            duration_seconds=5,
            number_of_videos=1,
            resolution=VIDEO_RESOLUTION,
        ),
    )
    # Poll until the video is ready (video generation takes ~1-2 minutes)
    while not operation.done:
        time.sleep(10)
        operation = client.operations.get(operation.name)
    return operation.response.generated_videos[0].video.video_bytes


async def generate_one(
    client: genai.Client,
    semaphore: asyncio.Semaphore,
    timestamp: str,
    scene: str,
    index: int,
    total: int,
) -> tuple[str, bool]:
    filename = ts_to_filename(timestamp)
    ext = "mp4" if MODE == "video" else "png"
    out_path = OUTPUT_DIR / f"{filename}.{ext}"

    if out_path.exists():
        print(f"[{index}/{total}] skip  {filename}.{ext}")
        return filename, True

    async with semaphore:
        if MODE == "video":
            full_prompt = (
                f"Animated lofi chibi clip, 5 seconds, 16:9. "
                f"Chibi couple — man and woman — flat pastel colors, simple outlines, no 3D, no shading. "
                f"Soft warm pastel background. Gentle smooth animation. "
                f"Script moment: \"{scene}\". "
                f"Show the couple reacting to this moment with natural character movement "
                f"and camera motion that matches the emotion."
            )
            caller = _call_veo
        elif _model_key in _GEMINI_MODELS:
            full_prompt = (
                f"{STYLE}\n\n"
                f"Script moment: \"{scene}\"\n\n"
                f"Draw one chibi illustration that captures the emotion and story of this moment. "
                f"Show the couple in a setting that naturally fits what's happening."
            )
            caller = _call_nano_banana
        else:
            full_prompt = f"{STYLE}\n\nScene: {scene}"
            caller = _call_imagen

        max_retries = 5

        for attempt in range(max_retries):
            try:
                media_bytes = await asyncio.to_thread(caller, client, full_prompt)
                out_path.write_bytes(media_bytes)
                print(f"[{index}/{total}] ✓  {filename}.{ext}")
                return filename, True

            except Exception as e:
                is_rate_limit = "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)
                if is_rate_limit and attempt < max_retries - 1:
                    match = re.search(r"retryDelay.*?(\d+)s", str(e))
                    wait = int(match.group(1)) + 5 if match else 60
                    print(f"[{index}/{total}] rate limit — waiting {wait}s (attempt {attempt + 1}/{max_retries})...")
                    await asyncio.sleep(wait)
                else:
                    print(f"[{index}/{total}] ✗  {filename} — {e}")
                    return filename, False

# ── Main ──────────────────────────────────────────────────────────────────────

async def main() -> None:
    client = genai.Client(api_key=API_KEY)

    script_text = get_script_text()
    segments = parse_script(script_text)

    if not segments:
        print("\nNo timestamps found. Make sure your script uses format (0:00), (1:23), etc.")
        sys.exit(1)

    print(f"\nFound {len(segments)} timestamps.\n")

    # Step 1: text model → scene descriptions
    descriptions = build_scene_descriptions(client, segments)

    # Step 2: generate images or video clips
    friendly = _model_key.replace("_", " ").title()
    asset = "clips" if MODE == "video" else "images"
    total = len(descriptions)
    print(f"Step 2/2 — Generating {total} {asset} with {friendly} ({MODEL})")
    print(f"Output → {OUTPUT_DIR}\n")

    semaphore = asyncio.Semaphore(1)
    tasks = [
        generate_one(client, semaphore, ts, scene, i + 1, total)
        for i, (ts, scene) in enumerate(descriptions)
    ]
    results = await asyncio.gather(*tasks)

    ok = sum(1 for _, success in results if success)
    failed = [f for f, success in results if not success]

    print(f"\n{'='*42}")
    print(f"Done: {ok}/{total} {asset} saved to {OUTPUT_DIR}")
    if failed:
        print(f"Failed ({len(failed)}): {', '.join(failed)}")
        print("Re-run with the same script to retry — done images are skipped.")


if __name__ == "__main__":
    asyncio.run(main())
