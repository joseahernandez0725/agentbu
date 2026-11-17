# Technology

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.14, FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL 18 | Same family as ContaBu, for a future integration |
| Frontend | React + Vite, installable **PWA** (mobile-first) | One app for phone and desktop |
| Reasoning | **Nebius Token Factory**, OpenAI-compatible API. Nemotron family for text, Nemotron VL for photos | Low cost (cents per business per month) |
| Cards | Pillow, from per-industry templates | Free, honest, fast |
| Capture | MCP server, Chrome extension (Manifest V3), PWA upload | Where owners research today |
| Phase 2 | ffmpeg slideshows from real photos with captions; optional Kokoro-82M voice (CPU) | Short videos without AI-generated footage |
| Phase 3 | WhatsApp Cloud API (links, photos, voice notes), faster-whisper transcription | After the hackathon |
| Hosting | Google Cloud Run (scales to zero) + Firebase Hosting + Cloudflare DNS, at `*.contabu.com` | Near-zero cost until end of judging |

## Rules

- **Language:** code, comments and docs are written in **English**. UI strings and generated content are in
  **English and Spanish** (bilingual where the industry's style pack requires it).
- **Secrets:** API keys (Nebius and any others) live only in **environment variables**, never committed. The repo is
  **public**.

## Notes

- Reasoning goes through the OpenAI-compatible API surface, so swapping providers later is low-friction.
- Cards and carousels are **composed** from templates and the owner's real photos, never AI-generated (a v1 non-goal and
  an honesty rule).
- Voice, video and transcription are phase 2 and 3; nothing in phase 1 depends on them.
- ContentBu is **itself an MCP server** that Kiro calls during development to test capture end to end, and it is the
  phase-1 capture connector for ChatGPT and Claude.
- **Packaging:** two Python projects. `agentbu` (`agentbu/backend`) is the base; `contentbu` (`apps/contentbu/backend`)
  depends on it and registers through the entry-point group `agentbu.apps`. One backend process serves every installed
  app. Production entry point: `uvicorn agentbu.api.app:create_default_app --factory`.
