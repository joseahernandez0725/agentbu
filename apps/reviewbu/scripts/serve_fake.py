"""A local development server for the owner's routes with a FAKE model and an IN-MEMORY store. No database, no network, no real token.

    python apps/reviewbu/scripts/serve_fake.py [--port 8101]

It exists so the owner page can be built and checked without a database. The authentication is replaced (any request is the demo
business's owner), the store is lost when the process stops, and the "model" is a few canned replies: a review that holds the word
BADMODEL gets a reply with a price and an offer (to show a refusal), a review in Spanish gets a Spanish reply, anything else an English
one. Nothing here is the real app's behaviour except the routes, the checks and the limits, which are the real code.
Run it with the base's virtualenv. Stop it with Ctrl+C (or by the process id of whoever started it).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "backend"), str(HERE.parent / "backend" / "tests")]

import uvicorn  # noqa: E402

from agentbu.api.app import create_app  # noqa: E402
from agentbu.api.deps import get_session  # noqa: E402
from agentbu.auth.deps import PWA_AUTH  # noqa: E402
from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer  # noqa: E402
from app_support import MemoryStore, components, profile_object  # noqa: E402
from reviewbu.api import owner  # noqa: E402
from reviewbu.limits import ReviewBuLimits  # noqa: E402
from reviewbu.plugin import ReviewbuPlugin  # noqa: E402

DEMO_ID = "00000000-0000-4000-8000-000000000101"
_SPANISH = ("gracias", "reseña", "cuánto", "cuanto", "precio", "excelente", "trabajo", "muy ")


def fake_model(**kwargs):
    content = kwargs["messages"][0]["content"]
    review = content.split("<review-", 1)[1].split("</review-", 1)[0].lower()
    if "badmodel" in review:
        return {"language": "en", "reply": "Thanks! It costs $90, with a free estimate, and we guarantee the work."}
    if any(word in review for word in _SPANISH):
        return {"language": "es", "reply": "Gracias por tu reseña. Nos alegra que te haya gustado. Puedes escribirnos al (555) 555-0101."}
    return {"language": "en", "reply": "Thank you for the kind review. We are glad we could help. You can reach us at (555) 555-0101."}


def build_app():
    store = MemoryStore()
    pieces = components(FakeNebiusClient(default=fake_model), FakePriceReviewer())

    class Repo:
        def __init__(self, session): ...

        async def get_profile(self, business_id):
            return profile_object()

    async def take_slot(session, limits, business_id):
        return None

    owner.HandoffRepository = lambda session: store  # type: ignore[assignment]
    owner.MemoryRepository = Repo  # type: ignore[assignment]
    owner.take_draft_slot = take_slot  # type: ignore[assignment]

    async def factory(repo, business_id):
        return pieces

    app = create_app(None, plugins=[ReviewbuPlugin(factory)], limits=ReviewBuLimits())  # type: ignore[arg-type]

    async def no_auth():
        return None

    async def no_session():
        yield None

    app.dependency_overrides[PWA_AUTH] = no_auth
    app.dependency_overrides[get_session] = no_session
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8101)
    args = parser.parse_args()
    print(f"fake ReviewBu on http://127.0.0.1:{args.port}  business id {DEMO_ID}  (any token works; store is in memory)")
    uvicorn.run(build_app(), host="127.0.0.1", port=args.port, log_level="warning", access_log=False)
