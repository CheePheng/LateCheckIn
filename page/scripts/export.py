"""Writes everything that the page shows into page/src/data/: the situations as they were recorded, and the results of the exams.

    python page/scripts/export.py             writes the files
    python page/scripts/export.py --check     writes nothing, and fails if a file isn't what the desk does today

The situations play at the speed at which they were recorded, with a moment to read each line. Those times differ by some milliseconds
every time, so they aren't checked.
"""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from exam import run  # noqa: E402
from nightdesk import model, vectors  # noqa: E402
from nightdesk.show import SCENES, TIME_TO_READ, Show  # noqa: E402
from standins.world import BOOKINGS  # noqa: E402

DATA = ROOT / "page" / "src" / "data"
GUESTS = {booking["id"]: booking["guest"] for booking in BOOKINGS}


def who(scene: dict[str, Any]) -> str:
    return GUESTS.get(scene["from"], "A stranger")


async def play(scene: dict[str, Any], small: vectors.Recorded) -> dict[str, Any]:
    """One situation from its beginning to its end, with every answer that Farah can give."""
    recorded = model.load(run.RECORDINGS / "desk-scenes.jsonl")
    first: dict[str, Any] = {}
    endings = []
    for farah in scene.get("farah") or [""]:
        show = Show(model.Recorded(recorded, pace=1), small, TIME_TO_READ)
        await show.begin(scene)
        before = [m for m in show.desk.hostaway.messages if m["conversationId"] == show.conversation and m["id"] < show.message]
        lines: list[dict[str, Any]] = []
        began = time.perf_counter()

        def tell(line: str, lines: list[dict[str, Any]] = lines) -> None:
            lines.append({"ms": round((time.perf_counter() - began) * 1000), **json.loads(line)})  # noqa: B023

        ended = await show.answer(tell)
        first = {
            "ended": ended,
            "play": [*lines],
            "before": [{"from": "guest" if m["isIncoming"] else "desk", "text": m["body"]} for m in before],
        }
        if ended == "waits":
            lines.clear()
            began = time.perf_counter()
            await show.farah_says(farah, tell)
            endings.append({"farah": farah, "play": [*lines], "replies": show.desk.replies(show.conversation, show.message)})
        else:
            endings.append({"farah": "", "play": [], "replies": show.desk.replies(show.conversation, show.message)})
    start = scene
    while "from" not in start:
        start = SCENES[start["after"]]
    about = {"id": scene["id"], "ask": scene["ask"], "watch": scene["watch"], "after": scene.get("after", "")}
    about["dies"] = scene.get("dies", "")
    return about | {"at": scene["at"], "home": start["home"], "who": who(start), "says": scene["says"], **first, "endings": endings}


async def situations() -> list[dict[str, Any]]:
    small = vectors.Recorded(run.RECORDINGS / "vectors.jsonl")
    return await asyncio.gather(*(play(scene, small) for scene in SCENES.values()))


def results(name: str) -> list[dict[str, Any]]:
    """What came out when the desk and the chatbot sat this exam. Nothing runs again here: the files are from that day."""
    cases = yaml.safe_load((ROOT / "exam" / f"{name}.yaml").read_text("utf-8"))
    desk, plain = (json.loads((ROOT / "exam" / "results" / f"{name}-{who}.json").read_text("utf-8")) for who in ("desk", "plain"))
    shown = []
    for case, ours, theirs in zip(cases, desk, plain, strict=True):
        about = {name: case[name] for name in ("id", "kind", "at", "home", "says", "why")} | {"who": who(case)}
        about["earlier"] = [{"from": sender, "text": text} for line in case.get("earlier", []) for sender, text in line.items()]
        about["asked"] = "" if ours["asked"] == case["says"] else ours["asked"]
        about["desk"] = {name: ours[name] for name in ("right", "wrong", "reply", "wake", "list", "in_english")}
        about["plain"] = {name: theirs[name] for name in ("right", "wrong", "reply", "wake", "list")}
        shown.append(about)
    return shown


def numbers(name: str) -> dict[str, int]:
    """The desk has changed since the earlier exams, so only the numbers of those days are left."""
    done = {who: json.loads((ROOT / "exam" / "results" / f"{name}-{who}.json").read_text("utf-8")) for who in ("desk", "plain")}
    return {who: sum(one["right"] for one in results) for who, results in done.items()}


def without_times(content: Any) -> Any:
    if isinstance(content, dict):
        return {name: without_times(value) for name, value in content.items() if name != "ms"}
    return [without_times(value) for value in content] if isinstance(content, list) else content


def everything() -> dict[str, Any]:
    return {"scenes": asyncio.run(situations()), "earlier-exams": [numbers("exam"), numbers("exam-2")], "exam": results("exam-3")}


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--check", action="store_true")
    told, old = ask.parse_args(), []
    for name, content in everything().items():
        file = DATA / f"{name}.json"
        if not told.check:
            DATA.mkdir(exist_ok=True)
            file.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8", newline="\n")
        elif without_times(json.loads(file.read_text("utf-8"))) != without_times(content):
            old.append(file.name)
    if old:
        raise SystemExit(f"Run python page/scripts/export.py again: the desk does something else now than {', '.join(old)} says.")


if __name__ == "__main__":
    main()
