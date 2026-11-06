# Technology

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.14, FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL | Same family as ContaBu, for a future integration |
| Frontend | React + Vite, installable **PWA** (mobile-first) | One app for phone and desktop |
| Reasoning | **Nebius Token Factory**, OpenAI-compatible API. Nemotron family for text, Nemotron VL for photos | Low cost (cents per business per month) |
| Voice | **Kokoro-82M** (`kokoro-onnx`), CPU, English and Spanish voices | Free, local, no GPU |
| Transcription | faster-whisper (small), CPU | Voice notes from WhatsApp and the app |
| Video and images | Pillow + ffmpeg: vertical 9:16 reels, cards and carousels from real photos | Free, honest, fast |
| Capture | WhatsApp Cloud API (Telegram bot as fallback), MCP server, Chrome extension (Manifest V3) | Phone-first owners |
| Hosting | Google Cloud Run (scales to zero) + Firebase Hosting + Cloudflare DNS, at `*.contabu.com` | Near-zero cost until end of judging |

## Rules

- **Language:** code, comments and docs are written in **English**. UI strings and generated content are in
  **English and Spanish** (bilingual where the style pack requires it).
- **Secrets:** API keys (Nebius, WhatsApp, and any others) live only in **environment variables**, never committed. The
  repo is **public**.

## Notes

- Reasoning goes through the OpenAI-compatible API surface, so swapping providers later is low-friction.
- Voice and transcription run on CPU, no GPU required — important for Cloud Run's scale-to-zero economics.
- Visuals are **composed** from the owner's real photos and clips, never AI-generated (a v1 non-goal and an honesty rule).
- ContentBu is **itself an MCP server** that Kiro calls during development to test capture end to end.
