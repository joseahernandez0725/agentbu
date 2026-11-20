"""Construction task 4.3: fictional businesses for the phone-size check of "Add research", and a backend to serve them.

A developer tool, not part of the test suite and not imported by the app. It names industries, so it lives outside the
base (the K9 scan). Run it from ``apps/contentbu/backend`` with the virtual environment active::

    python ../scripts/research_check.py seed              # migrate the test database, create the fictional businesses
    python ../scripts/research_check.py serve --port 8202 # the real app on that port (no Nebius or Firebase call is made)
    python ../scripts/research_check.py cleanup           # delete everything ``seed`` created and leave the schema as found

It uses the disposable ``*_test`` database from ``TEST_DATABASE_URL`` (read through ``agentbu.config``, never ``.env``
directly) and refuses any other. What it writes to ``.local/research-check/state.json`` (git-ignored) is throwaway: business ids
and tokens of fictional businesses that ``cleanup`` deletes. Only ids and names are printed.

What ``seed`` creates (all fictional, no real business data):

* ``Research Check Contractor`` (construction, Spanish first, a ``pwa`` token): a photo idea ready for research, a second photo
  idea, an idea with no photo, and these captures: a ChatGPT research with a source, a page with no source, a Google search
  (a query: never offered), and a photo not attached to any idea (never offered).
* ``Research Check Demo`` (construction, declared a public demo, so the device has no token for it and it is view only): a photo idea
  and one research capture, to see the refusal a view-only business gets.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[3]  # apps/contentbu/scripts -> repository root
BACKEND = ROOT / "apps" / "contentbu" / "backend"
ALEMBIC_INI = ROOT / "agentbu" / "backend" / "alembic.ini"
STATE = ROOT / ".local" / "research-check" / "state.json"
sys.path.insert(0, str(BACKEND))

from PIL import Image  # noqa: E402
from agentbu.testing.fixtures import alembic_env  # noqa: E402
from sqlalchemy import delete  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from contentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository  # noqa: E402
from agentbu.config import DatabaseTestSettings  # noqa: E402
from contentbu.limits import ContentBuLimits
from agentbu.models import Business  # noqa: E402
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput  # noqa: E402
from contentbu.repository import IdeaInput, ContentRepository

TAG = "Research Check"
RULE_DATA = {"license_number": "0000000", "license_state": "CA"}
SOURCE = ({"url": "https://www.energy.example.gov/rebates", "title": "Heat pump rebates"},)


def _test_url() -> str:
    url = DatabaseTestSettings().TEST_DATABASE_URL
    if not url:
        raise SystemExit("TEST_DATABASE_URL is not set")
    if not (make_url(url).database or "").endswith("_test"):
        raise SystemExit("TEST_DATABASE_URL must name a *_test database")
    return url


def _alembic(*args: str) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), "-x", "db=test", *args], cwd=BACKEND, env=alembic_env(), capture_output=True, text=True, timeout=120
    )
    if proc.returncode != 0:
        raise SystemExit(f"alembic {' '.join(args)} failed:\n{proc.stderr[-800:]}")


def _factory(url: str) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(create_async_engine(url), class_=AsyncSession, expire_on_commit=False)


def _photo(color: tuple[int, int, int]) -> bytes:
    out = BytesIO()
    Image.new("RGB", (640, 480), color).save(out, format="JPEG")
    return out.getvalue()


def _photo_capture(note: str, description: str, color: tuple[int, int, int]) -> CaptureInput:
    return CaptureInput(
        content=f"Owner's note: {note}\n\nWhat the photo shows: {description}",
        media_type="photo",
        owner_note=note,
        photo_description=description,
        photo_jpeg=_photo(color),
    )


async def seed() -> None:
    url = _test_url()
    _alembic("upgrade", "head")
    factory = _factory(url)
    state: dict = {"businesses": {}, "tokens": {}, "demo": []}
    async with factory() as session:
        repo = ContentRepository(session)

        async def business(name: str, language: str):
            biz, _, _ = await repo.upsert_business_profile(
                "construction",
                BusinessProfileInput(
                    name=f"{TAG} {name}", owner_language=language, rule_data=RULE_DATA, topics=("repairs",), audience=("homeowners",)
                ),
            )
            return biz

        main = await business("Contractor", "es")
        demo = await business("Demo", "en")

        # The main business. The first idea is the one the check adds research to.
        photo = await repo.add_capture(main.id, _photo_capture("Instalación de bomba de calor", "A white outdoor heat pump unit beside a house wall.", (176, 98, 52)))
        await repo.add_idea(main.id, IdeaInput(title="Heat pump installed", summary="A new heat pump on a house wall.", capture_ids=(photo.id,)))
        photo2 = await repo.add_capture(main.id, _photo_capture("Cambio de llave de paso", "A copper pipe with a new valve.", (60, 110, 150)))
        await repo.add_idea(main.id, IdeaInput(title="A new shut-off valve", capture_ids=(photo2.id,)))
        note = await repo.add_capture(main.id, CaptureInput(content="Notas sobre permisos de remodelación de cocina."))
        await repo.add_idea(main.id, IdeaInput(title="Kitchen permits (no photo)", capture_ids=(note.id,)))
        await repo.add_capture(
            main.id,
            CaptureInput(
                content="The state rebate for a heat pump is up to $1,500.",
                source_type="mcp",
                origin_app="ChatGPT",
                source_url=SOURCE[0]["url"],
                source_title=SOURCE[0]["title"],
                sources=SOURCE,
            ),
        )
        await repo.add_capture(
            main.id,
            CaptureInput(content="A page about insulation that has no source link.", source_type="extension", origin_app="Chrome", verified=False),
        )
        await repo.add_capture(
            main.id,
            CaptureInput(content="heat pump rebate california", source_type="extension", origin_app="Google", verified=False),
        )
        await repo.add_capture(main.id, _photo_capture("Un trabajo sin idea", "A tiled wall.", (90, 160, 90)))

        # The demo business: view only on the device.
        d_photo = await repo.add_capture(demo.id, _photo_capture("Demo job", "A white heat pump unit.", (130, 90, 170)))
        await repo.add_idea(demo.id, IdeaInput(title="A demo heat pump", capture_ids=(d_photo.id,)))
        await repo.add_capture(
            demo.id,
            CaptureInput(
                content="A demo rebate note.", source_type="mcp", origin_app="ChatGPT",
                source_url=SOURCE[0]["url"], source_title="Demo rebates", sources=SOURCE,
            ),
        )
        state["businesses"] = {"main": [str(main.id), f"{TAG} Contractor"], "demo": [str(demo.id), f"{TAG} Demo"]}
        state["demo"] = [str(demo.id)]
    async with factory() as session:
        state["tokens"] = {"main": (await TokenRepository(session).issue(main.id, "pwa")).token}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    for key, (bid, name) in state["businesses"].items():
        print(f"{key}: {bid}  {name}")
    print(f"state written to {STATE.relative_to(ROOT)} (git-ignored, throwaway)")


def serve(port: int) -> None:
    import uvicorn

    state = json.loads(STATE.read_text(encoding="utf-8"))
    limits = ContentBuLimits(public_demo_business_ids=tuple(UUID(i) for i in state["demo"]))
    # Attaching research calls no model, so nothing here reaches Nebius.
    uvicorn.run(create_app(_factory(_test_url()), limits=limits), host="127.0.0.1", port=port, log_level="warning")


async def cleanup() -> None:
    url = _test_url()
    if STATE.exists():
        state = json.loads(STATE.read_text(encoding="utf-8"))
        factory = _factory(url)
        async with factory() as session:
            for bid, _name in state["businesses"].values():
                await session.execute(delete(ContentPost).where(ContentPost.business_id == UUID(bid)))
                await session.execute(delete(Business).where(Business.id == UUID(bid)))
            await session.commit()
        STATE.unlink()
    _alembic("downgrade", "base")  # the schema is left as pytest leaves it: empty
    print("fictional businesses deleted; test schema downgraded to base")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, required=True)
    sub.add_parser("cleanup")
    args = parser.parse_args()
    if args.command == "seed":
        asyncio.run(seed())
    elif args.command == "serve":
        serve(args.port)
    else:
        asyncio.run(cleanup())


if __name__ == "__main__":
    main()
