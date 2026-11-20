"""Publishing task 8: fictional businesses for the phone-size check, and a backend to serve them.

A developer tool, not part of the test suite and not imported by the app. It names industries, so it lives outside the
base (the K9 scan). Run it from ``apps/contentbu/backend`` with the virtual environment active::

    python ../scripts/publishing_check.py seed             # migrate the test database, create the fictional businesses
    python ../scripts/publishing_check.py serve --port 8201  # the real app on that port (no Nebius or Firebase call is possible)
    python ../scripts/publishing_check.py cleanup          # delete everything ``seed`` created and leave the schema as found

It uses the disposable ``*_test`` database from ``TEST_DATABASE_URL`` (read through ``agentbu.config``, never ``.env``
directly) and refuses any other. What it writes to ``.local/publishing-check/state.json`` (git-ignored) is throwaway: business ids and
tokens of fictional businesses that ``cleanup`` deletes. Nothing here is printed except ids and names.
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
STATE = ROOT / ".local" / "publishing-check" / "state.json"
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
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import (
    ClaimInput,
    IdeaInput,
    ContentRepository,
    PostInput,
)
from sqlalchemy import update  # noqa: E402

NOW_TAG = "Publishing Check"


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


def _photo() -> bytes:
    out = BytesIO()
    Image.new("RGB", (640, 480), (176, 98, 52)).save(out, format="JPEG")
    return out.getvalue()


async def _post(repo, session, bid, idea, cap, *, network, texts, status="approved", compliant=True, url=None):
    post = await repo.save_post(
        bid,
        PostInput(
            idea_id=idea.id,
            post_text=texts[0][1],
            network=network,
            deterministic_compliant=True,
            texts=tuple(texts),
            claims=(ClaimInput(texts[0][1][:40], cap.id),),
            photo_capture_id=cap.id if cap.media_type == "photo" else None,
        ),
    )
    values: dict = {"status": status, "deterministic_compliant": compliant}
    if not compliant:
        values |= {
            "non_compliance_reason": "This post is longer than the network allows.",
            "failed_checks": [{"check": "length_limit", "reason": "This post is longer than the network allows.", "data": {"length": 400, "max_length": 280}}],
        }
    if status == "posted":
        import datetime as dt

        values |= {"posted_at": dt.datetime(2026, 11, 12, 15, 30, tzinfo=dt.UTC), "posted_url": url}
    await session.execute(update(ContentPost).where(ContentPost.id == post.id).values(**values))
    await session.commit()
    return post


async def seed() -> None:
    url = _test_url()
    _alembic("upgrade", "head")
    factory = _factory(url)
    state: dict = {"businesses": {}, "tokens": {}, "demo": []}
    async with factory() as session:
        repo = ContentRepository(session)

        async def business(slug, name, language, rule_data=None):
            biz, _, _ = await repo.upsert_business_profile(
                slug,
                BusinessProfileInput(
                    name=name, owner_language=language, rule_data=rule_data or {}, topics=("repairs",), audience=("homeowners",)
                ),
            )
            return biz

        alpha = await business("professional-services", f"{NOW_TAG} Alpha Accounting", "en")
        beta = await business("construction", f"{NOW_TAG} Beta Remodeling", "es", {"license_number": "0000000", "license_state": "CA"})
        demo = await business("professional-services", f"{NOW_TAG} Demo Bookkeeping", "en")

        # Alpha: a new idea, an approved X post, an approved paste-network post, a draft, and an approved post that fails a check.
        a_cap = await repo.add_capture(alpha.id, CaptureInput(content="Quarterly estimated taxes are due on 15 April.", source_url="https://www.irs.gov/x", source_title="IRS"))
        await repo.add_idea(alpha.id, IdeaInput(title="Quarterly estimated taxes, in plain words", summary="From what you read about quarterly taxes.", capture_ids=(a_cap.id,)))
        for network, text, kwargs in (
            ("x", "Quarterly estimated taxes are due on 15 April. Put the date in your calendar today.", {}),
            ("linkedin", "A short note for small teams: quarterly estimated taxes are due on 15 April, and a reminder a week before saves a late fee.", {}),
            ("x", "A draft that is still being written.", {"status": "draft"}),
            ("x", "An approved post that now fails a length check, so it cannot be published until it is edited.", {"compliant": False}),
        ):
            idea = await repo.add_idea(alpha.id, IdeaInput(title=f"Idea for {network}", capture_ids=(a_cap.id,), status="used"))
            await _post(repo, session, alpha.id, idea, a_cap, network=network, texts=(("en", text),), **kwargs)

        # Beta: a bilingual photo post for a network that takes no prefilled text, and one without a photo.
        b_photo = await repo.add_capture(
            beta.id,
            CaptureInput(content="Owner's note: cambio de llave de paso.", media_type="photo", owner_note="Cambio de llave de paso", photo_description="A copper pipe with a new valve", photo_jpeg=_photo()),
        )
        b_idea = await repo.add_idea(beta.id, IdeaInput(title="Why a shut-off valve matters", capture_ids=(b_photo.id,), status="used"))
        await _post(repo, session, beta.id, b_idea, b_photo, network="instagram", texts=(("es", "Cambiamos esta llave de paso hoy. Sabe dónde está la suya."), ("en", "We replaced this shut-off valve today. Know where yours is.")))
        b_idea2 = await repo.add_idea(beta.id, IdeaInput(title="Permits for a small remodel", capture_ids=(b_photo.id,), status="used"))
        await _post(repo, session, beta.id, b_idea2, b_photo, network="facebook", texts=(("es", "Antes de remodelar, pregunte si necesita permiso."), ("en", "Before you remodel, ask whether you need a permit.")))

        # Demo: one posted post with its link, shown read only.
        d_cap = await repo.add_capture(demo.id, CaptureInput(content="Bank reconciliations catch most errors.", source_url="https://example.com/a", source_title="Guide"))
        d_idea = await repo.add_idea(demo.id, IdeaInput(title="Reconcile every month", capture_ids=(d_cap.id,), status="used"))
        await _post(repo, session, demo.id, d_idea, d_cap, network="linkedin", texts=(("en", "Reconcile your bank accounts every month."),), status="posted", url="https://www.linkedin.com/posts/demo-bookkeeping_reconcile-1")

        state["businesses"] = {"alpha": [str(alpha.id), f"{NOW_TAG} Alpha Accounting"], "beta": [str(beta.id), f"{NOW_TAG} Beta Remodeling"], "demo": [str(demo.id), f"{NOW_TAG} Demo Bookkeeping"]}
        state["demo"] = [str(demo.id)]
    async with factory() as session:
        tokens = TokenRepository(session)
        state["tokens"] = {
            "alpha": (await tokens.issue(alpha.id, "pwa")).token,
            "beta": (await tokens.issue(beta.id, "pwa")).token,
            "alpha_mcp": (await tokens.issue(alpha.id, "mcp")).token,  # a token of the wrong label, for the refusal check
        }
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    for key, (bid, name) in state["businesses"].items():
        print(f"{key}: {bid}  {name}")
    print(f"state written to {STATE.relative_to(ROOT)} (git-ignored, throwaway)")


def serve(port: int) -> None:
    import uvicorn

    state = json.loads(STATE.read_text(encoding="utf-8"))
    factory = _factory(_test_url())
    limits = ContentBuLimits(public_demo_business_ids=tuple(UUID(i) for i in state["demo"]))
    # The default component factory builds Nebius clients only when a request needs them; the check never generates anything.
    uvicorn.run(create_app(factory, limits=limits), host="127.0.0.1", port=port, log_level="warning")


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
