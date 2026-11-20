"""Professional-services languages: fictional businesses for the phone-size check, and a backend to serve them.
A developer tool, not part of the test suite and not imported by the app. It names industries, so it lives outside the
base (the K9 scan). Run it from ``apps/contentbu/backend`` with the virtual environment active::
    python ../scripts/languages_check.py seed              # migrate the test database, create the fictional businesses
    python ../scripts/languages_check.py serve --port 8203 # the real app on that port (no Nebius or Firebase call is possible)
    python ../scripts/languages_check.py cleanup           # delete everything ``seed`` created and leave the schema as found
It uses the disposable ``*_test`` database from ``TEST_DATABASE_URL`` (read through ``agentbu.config``, never ``.env``
directly) and refuses any other. What it writes to ``.local/languages-check/state.json`` (git-ignored) is throwaway: business ids
and tokens of fictional businesses that ``cleanup`` deletes. Only ids and names are printed.
What ``seed`` creates (all fictional, no real business data), each with a new idea, an English post and a post in English
and Spanish:
* ``Languages Check English Co`` (professional-services, owner reads English, no default languages).
* ``Languages Check Spanish Co`` (professional-services, owner reads Spanish, no default languages).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[3]  # apps/contentbu/scripts -> repository root
BACKEND = ROOT / "apps" / "contentbu" / "backend"
ALEMBIC_INI = ROOT / "agentbu" / "backend" / "alembic.ini"
STATE = ROOT / ".local" / "languages-check" / "state.json"
sys.path.insert(0, str(BACKEND))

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
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import (
    ClaimInput,
    IdeaInput,
    ContentRepository,
    PostInput,
)

TAG = "Languages Check"
EN = "Quarterly estimated taxes are due on 15 April. Check your own case with a tax professional."
ES = "Los impuestos estimados trimestrales vencen el 15 de abril. Revise su caso con un profesional de impuestos."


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


async def seed() -> None:
    url = _test_url()
    _alembic("upgrade", "head")
    factory = _factory(url)
    state: dict = {"businesses": {}, "tokens": {}}
    async with factory() as session:
        repo = ContentRepository(session)
        for key, name, language in (
            ("english", f"{TAG} English Co", "en"),
            ("spanish", f"{TAG} Spanish Co", "es"),
        ):
            biz, _, _ = await repo.upsert_business_profile(
                "professional-services",
                BusinessProfileInput(
                    name=name, owner_language=language, topics=("taxes",), audience=("small business owners",)
                ),
            )
            cap = await repo.add_capture(
                biz.id,
                CaptureInput(
                    content="Quarterly estimated taxes are due on 15 April.",
                    source_url="https://www.irs.gov/x",
                    source_title="IRS",
                ),
            )
            await repo.add_idea(
                biz.id,
                IdeaInput(title="Quarterly estimated taxes, in plain words", summary="From what you read.", capture_ids=(cap.id,)),
            )
            for title, network, texts in (
                ("One language", "x", (("en", "Quarterly taxes are due on 15 April. Check your case with a tax professional."),)),
                ("Two languages", "linkedin", (("en", EN), ("es", ES))),
            ):
                idea = await repo.add_idea(biz.id, IdeaInput(title=title, capture_ids=(cap.id,), status="used"))
                await repo.save_post(
                    biz.id,
                    PostInput(
                        idea_id=idea.id,
                        post_text=texts[0][1],
                        network=network,
                        deterministic_compliant=True,
                        texts=texts,
                        claims=(ClaimInput("Estimated taxes are due on 15 April.", cap.id),),
                    ),
                )
            state["businesses"][key] = [str(biz.id), name]
        await session.commit()
    async with factory() as session:
        tokens = TokenRepository(session)
        for key, (bid, _name) in state["businesses"].items():
            state["tokens"][key] = (await tokens.issue(UUID(bid), "pwa")).token
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    for key, (bid, name) in state["businesses"].items():
        print(f"{key}: {bid}  {name}")
    print(f"state written to {STATE.relative_to(ROOT)} (git-ignored, throwaway)")


def serve(port: int) -> None:
    import uvicorn

    factory = _factory(_test_url())
    # The default component factory builds Nebius clients only when a request needs them; the check never generates anything.
    uvicorn.run(create_app(factory, limits=ContentBuLimits()), host="127.0.0.1", port=port, log_level="warning")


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
