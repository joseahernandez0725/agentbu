"""Newline check: a developer tool (not a test, not imported by the app).

Sends the real generation request (the professional-services prompt for a fictional ContaBu-style post, the same
schema, response format and extra body as ``NebiusGenerator``) through ``NebiusClient`` and prints the **raw string the
model returned, before any parsing**. It then shows whether the string holds ``\\n`` escapes, how the parsed texts
look, and what the claims/texts survive (``normalize_raw_post``).

Usage (from ``skeleton/backend``)::

    .venv/bin/python scripts/newline_check.py [--languages en,es] [--runs 2] [--no-schema]

The API key comes from the environment or the gitignored ``.env`` through ``Settings``; it is never printed. The
capture is fictional text; nothing is written to a database.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from contentbu.components.generator import multi_language_schema  # noqa: E402
from contentbu.components.nebius import NebiusClient  # noqa: E402
from contentbu.config import Settings  # noqa: E402
from contentbu.schemas import RawPost  # noqa: E402
from contentbu.services.texts import normalize_raw_post  # noqa: E402
from contentbu.style.loader import load_style_pack  # noqa: E402

CAPTURE = (
    "Estimated tax payments for 2026 are due 15 April, 15 June, 15 September and 15 January. "
    "Payments are due by those dates; if the date falls on a weekend or holiday the due date moves to the next business day. "
    "Self-employed people who expect to owe at least 1,000 dollars usually make quarterly payments."
)


def render(languages: list[str]) -> str:
    pack = load_style_pack("professional-services")
    return pack.generation_prompt.render(
        business_name="ContaBu", description="B2B AI bookkeeping.", audience=["small business owners"],
        voice_samples=["One shared folder, once a month. Your bookkeeper will thank you."],
        owner_edits=[], rejected_ideas=[], idea_title="Quarterly estimated taxes", idea_summary="Dates and who pays.",
        captures=[{"id": "cap-1", "content": CAPTURE, "source_url": "https://www.irs.gov/", "source_title": "IRS",
                   "origin_app": "", "verified": True, "kind": "research"}],
        today="Sunday, November 15, 2026", network_name="LinkedIn", max_length=3000, hard_rules=["No personalized tax advice."],
        languages=languages, required_lines=[], owner_language="en",
    )


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--languages", default="en,es")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--no-minlength", action="store_true", help="drop minLength from the texts' schema (diagnosis)")
    parser.add_argument("--pattern", default="", help="use this regex 'pattern' instead of minLength (diagnosis)")
    parser.add_argument("--no-schema", action="store_true", help="send json_object instead of the json_schema")
    args = parser.parse_args()
    languages = [x for x in args.languages.split(",") if x]
    settings = Settings()  # type: ignore[call-arg]
    client = NebiusClient(settings)
    raw_seen: list[str] = []
    inner = client._client.chat.completions
    original = inner.create

    async def recording(**kwargs):  # type: ignore[no-untyped-def]
        if args.no_schema:
            kwargs["response_format"] = {"type": "json_object"}
        res = await original(**kwargs)
        raw_seen.append(res.choices[0].message.content or "")
        return res

    inner.create = recording  # type: ignore[method-assign]
    prompt = render(languages)
    schema = multi_language_schema(tuple(languages))
    if args.pattern:
        for prop in schema["properties"]["texts"]["properties"].values():  # type: ignore[index]
            prop.pop("minLength", None)
            prop["pattern"] = args.pattern
    if args.no_minlength:
        for prop in schema["properties"]["texts"]["properties"].values():  # type: ignore[index]
            prop.pop("minLength", None)
    print(f"model={settings.NEBIUS_TEXT_MODEL} languages={languages} schema={'json_object' if args.no_schema else 'json_schema'}")
    for run in range(args.runs):
        raw_seen.clear()
        try:
            response = await client.complete(
                messages=[{"role": "user", "content": prompt}],
                response_schema=schema,
                model_id=settings.NEBIUS_TEXT_MODEL,
                purpose="generation",
                business_id=uuid.uuid4(),
            )
        except Exception as exc:  # a developer tool: show the failure class only
            print(f"--- run {run + 1}: {type(exc).__name__}")
            continue
        raw = raw_seen[-1] if raw_seen else response.raw_text
        print(f"--- run {run + 1}: RAW STRING FROM NEBIUS (repr) ---")
        print(repr(raw))
        print(f"raw contains backslash-n escapes: {raw.count(chr(92) + 'n')}; real newline characters in the raw string: {raw.count(chr(10))}")
        data = json.loads(raw)
        for lang, text in (data.get("texts") or {}).items():
            print(f"[{lang}] newlines after json.loads: {text.count(chr(10))}; double spaces: {text.count('  ')}; text repr:")
            print(repr(text))
        stored = normalize_raw_post(RawPost.model_validate(data), tuple(languages))
        print("after normalize_raw_post newlines:", {k: v.count(chr(10)) for k, v in stored.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
