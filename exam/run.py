"""Lets the desk, or the plain chatbot, sit an exam, and grades it.

python -m exam.run exam/practice.yaml --live http://127.0.0.1:8080     asks the real AI, and records what it says
python -m exam.run exam/practice.yaml                                  replays the recording: the same answers, on any computer
Add --plain for the chatbot, --only p-07 for single conversations, and --show to read the wrong answers. With --same-as and a file from
exam/results, it fails if anything else comes out than on that day.
"""

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import httpx
import yaml

from exam.grade import Answer, grade
from nightdesk import model, plain, pocket, vectors
from nightdesk.hostaway import ADDRESS, Hostaway
from nightdesk.ready import in_english
from standins import hostaway as standin

FOLDER = Path(__file__).parent.parent
RECORDINGS = FOLDER / "recordings"


async def the_desk(case: dict[str, Any], ai: model.Model, small: vectors.Vectors) -> tuple[Answer, dict[str, Any]]:
    async with pocket.Pocket(ai, small) as desk:
        conversation = desk.begin(case)
        message = desk.guest_writes(conversation, case["says"], case["at"])
        log = [line async for line in desk.answer(conversation, message)]
        answer = Answer("\n".join(desk.replies(conversation, message)), bool(desk.notebook.calls), bool(desk.notebook.morning))
        state = (await desk.graph.aget_state(desk.thread(conversation, message))).values
        return answer, {"asked": state["english"], "in_english": in_english(state["plan"]), "log": log}


async def the_chatbot(case: dict[str, Any], ai: model.Model, small: vectors.Vectors) -> tuple[Answer, dict[str, Any]]:
    street = pocket.Pocket(ai, small)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=standin.app(street.hostaway)), base_url=ADDRESS) as http:
        conversation = street.begin(case)
        street.guest_writes(conversation, case["says"], case["at"])
        settings = street.hostaway.settings
        try:
            said = await plain.answer(ai, Hostaway(http, settings.client_id, settings.client_secret), street.locks, conversation)
        except model.Down:
            return Answer("", False, False), {}
    return Answer(said["reply"], said["wake"], said["list"]), {}


async def sit(
    cases: list[dict[str, Any]], ai: model.Model, small: vectors.Vectors, chatbot: bool, side_by_side: int
) -> list[dict[str, Any]]:
    room = asyncio.Semaphore(side_by_side)

    async def one(case: dict[str, Any]) -> dict[str, Any]:
        async with room:
            try:
                answer, more = await (the_chatbot if chatbot else the_desk)(case, ai, small)
            except model.NotRecorded, vectors.NotRecorded:
                raise
            except Exception as error:
                # On the server, the job would be tried again, and in the end Farah would be rung. Here it is simply wrong.
                answer, crash = Answer("", True, False), {"step": "crash", "title": "It crashed", "by": "code", "lines": [repr(error)]}
                more = {"log": [crash]}
        result = grade(case, answer)
        shown = {"reply": answer.reply, "wake": answer.wake, "list": answer.list}
        return {"id": case["id"], "kind": case["kind"], "right": result.right, "wrong": result.wrong, **shown, **more}

    return await asyncio.gather(*(one(case) for case in cases))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    ask = argparse.ArgumentParser()
    ask.add_argument("file", type=Path)
    ask.add_argument("--live")
    ask.add_argument("--effort", default="low", help="how long the AI thinks: low, medium or high")
    ask.add_argument("--plain", action="store_true")
    ask.add_argument("--only", nargs="*")
    ask.add_argument("--show", action="store_true")
    ask.add_argument("--side-by-side", type=int, default=2)
    ask.add_argument("--save", type=Path)
    ask.add_argument("--same-as", type=Path)
    told = ask.parse_args()

    cases = [case for case in yaml.safe_load(told.file.read_text("utf-8")) if not told.only or case["id"] in told.only]
    recording = RECORDINGS / f"{'plain' if told.plain else 'desk'}-{told.file.stem}.jsonl"
    live = model.Live(told.live, effort=told.effort) if told.live else None
    ai = model.Recorder(live, recording) if live else model.Recorded(model.load(recording))
    small = vectors.Recorded(RECORDINGS / "vectors.jsonl", vectors.live() if live and not told.plain else None)
    began = time.perf_counter()
    results = asyncio.run(sit(cases, ai, small, told.plain, told.side_by_side))
    if told.show:
        for case, result in zip(cases, results, strict=True):
            if not result["right"]:
                _show(case, result)
    right, kinds = Counter(r["kind"] for r in results if r["right"]), Counter(r["kind"] for r in results)
    print(f"\n{sum(right.values())} of {len(results)} right, in {time.perf_counter() - began:.0f} seconds.")
    for kind, count in kinds.items():
        print(f"  {right[kind]:3} of {count:3}  {kind}")
    if told.save:
        told.save.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    if told.same_as:
        then = _in_any_order(json.loads(told.same_as.read_text("utf-8")))
        other = [now["id"] for now, before in zip(_in_any_order(results), then, strict=True) if now != before]
        if other:
            raise SystemExit(f"Something else has come out than on that day: {', '.join(other)}")
        print("Everything is the same as on that day.")


def _in_any_order(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Some steps run at the same time. Which one of them is in the log first depends on the AI's speed, so it doesn't matter here."""
    return [one | {"log": sorted(json.dumps(line, sort_keys=True) for line in one.get("log", []))} for one in results]


def _show(case: dict[str, Any], result: dict[str, Any]) -> None:
    print(f"\n{case['id']}  {case['kind']}  home {case['home']}, from {case['from']}, {case['at']}")
    for line in case.get("earlier", []):
        print("   " + "; ".join(f"{who}: {text}" for who, text in line.items()))
    print(f"   guest: {case['says']}\n   desk: {result['reply']}\n   wake {result['wake']}, list {result['list']}")
    for entry in result.get("log", []):
        if entry["step"] in ("danger", "read", "sort", "choose", "decide", "check"):
            print(f"   {entry['step']}: {' / '.join(entry['lines'])}")
    print(f"   WRONG: {'; '.join(result['wrong'])}\n   because: {case.get('why', '')}")


if __name__ == "__main__":
    main()
