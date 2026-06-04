# 🎨 YouTube Script → Image/Video Generator

Automatically generate **Lofi Chibi illustrations** or **animated video clips** for every timestamp in a YouTube script — powered by Google AI Studio.

Built for faceless YouTube channels (relationship advice, storytelling, explainers, etc.).

---

## ✨ Features

- **Parses any timestamped script** — just use `(0:00)` format
- **7 image models + 4 video models** — switch in `.env`
- **Smart model handling** — Gemini models read scripts directly; Imagen models get AI-generated scene descriptions first
- **Auto-retry on rate limits** — waits and retries up to 5 times
- **Skip completed files** — re-run safely to retry only failed images
- **Async generation** — fast parallel processing

---

## 🚀 Quick Start

### 1. Clone & set up virtual environment

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Mac/Linux
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Add your API key

Get a free API key from [Google AI Studio](https://aistudio.google.com/) → **Get API Key**.

Edit `.env`:
```
API_KEY=your_google_ai_studio_key_here
```

### 4. Run

```bash
# Option A — pass a script file
python generate_images.py my_script.txt

# Option B — paste interactively (press Enter twice when done)
python generate_images.py
```

---

## ⚙️ Configuration (`.env`)

### Mode
```bash
MODE=images     # Static illustrations (default)
MODE=video      # Animated video clips
```

### Image Models (`MODE=images`)

| Key | Model ID | $/image | Notes |
|-----|----------|---------|-------|
| `imagen_4_fast` | `imagen-4.0-fast-generate-001` | **$0.020** | ← cheapest, recommended |
| `imagen_3` | `imagen-3.0-generate-002` | $0.030 | solid quality |
| `nano_banana` | `gemini-2.5-flash-image` | $0.039 | Gemini, supports editing |
| `imagen_4` | `imagen-4.0-generate-001` | $0.040 | high quality |
| `imagen_4_ultra` | `imagen-4.0-ultra-generate-001` | $0.060 | best Imagen quality |
| `nano_banana_2` | `gemini-3.1-flash-image` | $0.067 | Gemini, supports editing |
| `nano_banana_pro` | `gemini-3-pro-image` | $0.134 | premium |

```bash
IMAGE_MODEL=imagen_4_fast   # Change to any key above
```

### Video Models (`MODE=video`)

| Key | Model ID | 720p | 1080p | 4K | Notes |
|-----|----------|------|-------|-----|-------|
| `veo_3_1_lite` | `veo-3.1-lite-generate-preview` | $0.05/s | $0.08/s | — | ← cheapest, recommended |
| `veo_3_1_fast` | `veo-3.1-fast-generate-preview` | $0.10/s | $0.12/s | $0.30/s | faster generation |
| `veo_2` | `veo-2.0-generate-001` | $0.35 flat | — | — | flat rate per video |
| `veo_3_1` | `veo-3.1-generate-preview` | $0.40/s | $0.40/s | $0.60/s | highest quality |

```bash
VIDEO_MODEL=veo_3_1_lite
VIDEO_RESOLUTION=1080p       # 720p | 1080p | 4k
```

---

## 📝 Script Format

Your script just needs timestamps in `(M:SS)` format. Example:

```
(0:00) Let me ask you something personal.
(0:05) When was the last time your partner looked at you
and you actually felt like they saw you?
(0:13) Because there are millions of couples right now...
```

The script handles any topic, any length, any number of timestamps automatically.

---

## 📂 Output

- **File input** → images/clips saved to a folder named after the script file (e.g., `my_script/`)
- **Interactive input** → saved to `output/`
- Files are named by timestamp: `0-00.png`, `0-05.png`, `1-24.png`, etc.

### Example run
```
Found 43 timestamps.

Step 1/2 — Skipped (imagen_4_fast reads scene descriptions via text model)

Step 2/2 — Generating 43 images with Imagen 4 Fast (imagen-4.0-fast-generate-001)
Output → C:\...\my_script

[1/43] ✓  0-00.png
[2/43] ✓  0-05.png
[3/43] ✓  0-13.png
...

==========================================
Done: 43/43 images saved to my_script
```

---

## 💰 Cost Estimates

For a **5-minute video with ~26 timestamps**:

| Mode | Model | Estimated Cost |
|------|-------|---------------|
| Images | Imagen 4 Fast | **~$0.52** |
| Images | Nano Banana | ~$1.01 |
| Video | Veo 3.1 Lite (720p) | ~$6.50 |
| Video | Veo 3.1 Fast (720p) | ~$13.00 |

---

## 🔁 Workflow

1. **Write script** — use Claude or write manually
2. **Record voiceover** — ElevenLabs (clone your voice) or record on your phone
3. **Transcribe** — Turboscribe (free, 3/day) to get timestamps
4. **Generate images** — `python generate_images.py my_script.txt`
5. **Edit in CapCut** — import images in timestamp order, add voiceover + captions + music
6. **Upload to YouTube**

---

## 📁 Project Structure

```
Relationship/
├── .env                  # API key + model config
├── generate_images.py    # Main script
├── my_script.txt         # Your timestamped script
├── requirements.txt      # Python dependencies
├── readme.md             # This file
└── Output/               # Generated images/clips
```