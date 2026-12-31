"""The desk behind the page. This runs in the visitor's browser: the real desk, with the stand-ins beside it.

Only the AI's answers are recorded, because a browser has no graphics card to spare. They take as long as they once took, so there is time
to pull the plug in the middle of a step.

    python -m nightdesk.show --live http://127.0.0.1:8080     asks the real AI everything that the scenes need, and records it
    python -m nightdesk.show                                  plays them all again from the recording
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from contextlib import aclosing
from pathlib import Path
from typing import Any

import yaml
from langgraph.types import Command

from nightdesk.model import Live, Model, Recorded, Recorder, Silent, load
from nightdesk.pocket import Pocket
from nightdesk.ready import in_english
from nightdesk.vectors import Recorded as RecordedVectors
from nightdesk.vectors import live as small_model

FOLDER = Path(__file__).parent.parent
RECORDINGS = FOLDER / "recordings"
SCENES: dict[str, dict[str, Any]] = {s["id"]: s for s in yaml.safe_load((FOLDER / "world" / "scenes.yaml").read_text("utf-8"))}
type Tell = Callable[[str], object]
TIME_TO_READ = 0.34
"""Steps of code take a millisecond. Nobody could read along, so on the page the next step waits this long after every line."""


class Show:
    """One conversation with the desk, for as long as somebody watches. It can be switched off at any moment, and go on after that."""

    def __init__(self, model: Model, vectors: RecordedVectors, time_to_read: float = 0) -> None:
        self.model, self.vectors, self.scene = model, vectors, ""
        self.time_to_read, self.read_until = time_to_read, 0.0
        self.conversation = self.message = 0
        self.running: asyncio.Future[None] | None = None

    async def begin(self, scene: dict[str, Any]) -> None:
        """An empty street for every conversation. A scene that comes after another one goes on where that one ended."""
        before = scene.get("after")
        if before and self.scene != before:
            await self.begin(SCENES[before])
            await self._at_once()
        if not before:
            self.desk = await Pocket(Silent() if scene.get("silent") else self.model, self.vectors).__aenter__()
            self.conversation = self.desk.begin(scene)
        self.message, self.scene = self.desk.guest_writes(self.conversation, scene["says"], scene["at"]), scene["id"]

    async def _at_once(self) -> None:
        """Nobody watches this one, so nobody has to wait for it."""
        pace, self.model.pace = getattr(self.model, "pace", 0), 0  # type: ignore[attr-defined]
        time_to_read, self.time_to_read = self.time_to_read, 0
        await self.answer(lambda _: None)
        self.model.pace, self.time_to_read = pace, time_to_read  # type: ignore[attr-defined]

    async def answer(self, tell: Tell) -> str:
        return await self._run({"conversation": self.conversation, "message": self.message}, tell)

    async def go_on(self, tell: Tell) -> str:
        """Another computer takes over. It knows nothing but what was saved."""
        return await self._run(None, tell)

    async def farah_says(self, text: str, tell: Tell) -> str:
        return await self._run(Command(resume=text), tell)

    def pull_the_plug(self) -> None:
        """Whatever the desk is doing right now is lost, like in a power cut."""
        if self.running:
            self.running.cancel()

    async def _run(self, start: Any, tell: Tell) -> str:
        self.running = asyncio.ensure_future(self._play(start, tell))
        try:
            await self.running
        except asyncio.CancelledError:
            return "dead"
        finally:
            self.running = None
        saved = await self.desk.graph.aget_state(self.desk.thread(self.conversation, self.message))
        return "waits" if saved.next else "done"

    async def _play(self, start: Any, tell: Tell) -> None:
        """Tells the page which step begins, and what every step has written into the log.

        If one of two steps was done when the computer died, the next computer tells its lines again. They are marked, so that nobody has
        to read them twice.
        """
        thread = self.desk.thread(self.conversation, self.message)
        stream: Any = self.desk.graph.astream(start, thread, stream_mode=["tasks", "updates"], durability="sync")
        async with aclosing(stream) as events:
            async for mode, event in events:
                if mode == "tasks" and "input" in event:
                    await self._let_them_read()
                    tell(json.dumps({"begins": event["name"]}))
                again = {"again": True} if "__metadata__" in event else {}
                for changes in event.values() if mode == "updates" else []:
                    if not isinstance(changes, dict):
                        continue
                    if changes.get("english") and "log" in changes:
                        tell(json.dumps({"asked": changes["english"]}, ensure_ascii=False))
                    if plan := changes.get("plan"):
                        tell(json.dumps({"answer": in_english(plan)}, ensure_ascii=False))
                    for line in changes.get("log", []):
                        tell(json.dumps({"log": line, **again}, ensure_ascii=False))
                        if not again:
                            self.read_until = max(self.read_until, asyncio.get_running_loop().time()) + self.time_to_read

    async def _let_them_read(self) -> None:
        """LangGraph has saved the last step here, and starts the next one only after this. So the plug stops exactly what they see."""
        still = self.read_until - asyncio.get_running_loop().time()
        if still > 0:
            await asyncio.sleep(still)


async def play_all(model: Model, vectors: RecordedVectors) -> list[dict[str, Any]]:
    """Every scene from its beginning to its end, with every answer that Farah can give."""
    results = []
    for scene in SCENES.values():
        for farah in scene.get("farah") or [""]:
            show, log = Show(model, vectors), list[dict[str, Any]]()

            def tell(line: str, log: list[dict[str, Any]] = log) -> None:
                log.append(json.loads(line))

            await show.begin(scene)
            ended = await show.answer(tell)
            if ended == "waits" and farah:
                ended = await show.farah_says(farah, tell)
            notebook, replies = show.desk.notebook, show.desk.replies(show.conversation, show.message)
            results.append(
                {"id": scene["id"], "farah": farah, "ended": ended, "replies": replies, "log": log}
                | {"wake": [call["why"] for call in notebook.calls.values()], "list": [x["about"] for x in notebook.morning.values()]}
            )
    return results


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    ask = argparse.ArgumentParser()
    ask.add_argument("--live")
    told = ask.parse_args()
    file = RECORDINGS / "desk-scenes.jsonl"
    model = Recorder(Live(told.live), file) if told.live else Recorded(load(file))
    vectors = RecordedVectors(RECORDINGS / "vectors.jsonl", small_model() if told.live else None)
    for result in asyncio.run(play_all(model, vectors)):
        print(f"\n{result['id']}: {result['ended']}")
        for line in result["log"]:
            if entry := line.get("log"):
                print(f"   {entry['title']} {' / '.join(entry['lines'])}")


if __name__ == "__main__":
    main()
