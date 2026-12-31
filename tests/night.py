"""A whole night through the real setup, while somebody keeps pulling the plug.

All 120 guests of the last exam write within two minutes. Each conversation has its own copy of the street, so that they don't get in each
other's way. Meanwhile the workers are killed at random, one every ten seconds or so, and n8n is started again once. In the end every guest
has to have exactly one answer, the same one as in the exam, and the phone must have rung exactly for those who needed it.

    python -m tests.night artifacts/night.json                              after deploy/start.sh
    python -m tests.night --record http://127.0.0.1:8080                    asks the real AI how it passes on what Farah says
"""

import argparse
import asyncio
import contextlib
import json
import random
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx
import yaml

from exam.grade import Answer, grade
from nightdesk.model import Live, Model, Recorded, Recorder, load
from nightdesk.pocket import Pocket
from nightdesk.vectors import Recorded as Vectors
from standins.doors_and_phone import Phone
from standins.world import listing_id

FOLDER = Path(__file__).parent.parent
RECORDINGS = FOLDER / "recordings"
EXAM = FOLDER / "exam" / "exam-3.yaml"
CASES: list[dict[str, Any]] = yaml.safe_load(EXAM.read_text("utf-8")) if EXAM.exists() else []


@dataclass
class Expected:
    replies: list[str]
    wake: list[str]
    morning: list[str]


async def in_one_process(case: dict[str, Any], model: Model, vectors: Vectors) -> Expected:
    """What the desk does when nothing breaks. After a call, Farah always says the same."""
    async with Pocket(model, vectors) as desk:
        conversation = desk.begin(case)
        message = desk.guest_writes(conversation, case["says"], case["at"])
        _ = [line async for line in desk.answer(conversation, message)]
        if desk.notebook.calls:
            _ = [line async for line in desk.farah_says(conversation, message, Phone.says)]
        calls, lines = desk.notebook.calls.values(), desk.notebook.morning.values()
        return Expected(desk.replies(conversation, message), [call["why"] for call in calls], sorted(line["about"] for line in lines))


async def all_in_one_process(model: Model) -> list[Expected]:
    vectors, room = Vectors(RECORDINGS / "vectors.jsonl"), asyncio.Semaphore(4)

    async def one(case: dict[str, Any]) -> Expected:
        async with room:
            return await in_one_process(case, model, vectors)

    return await asyncio.gather(*(one(case) for case in CASES))


def recorded() -> Recorded:
    return Recorded(load(RECORDINGS / "desk-exam-3.jsonl") | load(RECORDINGS / "desk-night.jsonl"))


class Plugs(Protocol):
    """How to pull the plug on this computer."""

    async def workers(self) -> list[str]: ...
    async def kill(self, worker: str) -> None: ...
    async def start(self, worker: str) -> None: ...
    async def restart_n8n(self) -> None: ...


class Docker:
    async def _run(self, *command: str) -> str:
        process = await asyncio.create_subprocess_exec("docker", *command, stdout=asyncio.subprocess.PIPE)
        out, _ = await process.communicate()
        assert process.returncode == 0, command
        return out.decode()

    async def workers(self) -> list[str]:
        return (await self._run("ps", "--quiet", "--filter", "label=com.docker.compose.service=worker")).split()

    async def kill(self, worker: str) -> None:
        await self._run("kill", worker)

    async def start(self, worker: str) -> None:
        await self._run("start", worker)

    async def restart_n8n(self) -> None:
        [n8n] = (await self._run("ps", "--quiet", "--filter", "label=com.docker.compose.service=n8n")).split()
        await self._run("restart", n8n)


@dataclass
class Night:
    plugs: Plugs
    standins: str = "http://127.0.0.1:8001"
    desk: str = "http://127.0.0.1:8000"
    guests_write_for: float = 120
    longest: float = 660
    killed: list[float] = field(default_factory=list)
    n8n_restarted: float = 0
    began: float = field(default_factory=time.monotonic)

    def now(self) -> float:
        return round(time.monotonic() - self.began, 1)

    async def play(self) -> dict[str, Any]:
        expected = await all_in_one_process(recorded())
        limits = httpx.Limits(max_connections=20)
        async with (
            httpx.AsyncClient(base_url=self.standins, headers={"Host": "api.hostaway.com"}, timeout=30, limits=limits) as hostaway,
            httpx.AsyncClient(base_url=self.standins, headers={"Host": "api.airtable.com"}, timeout=30) as airtable,
            httpx.AsyncClient(base_url=self.standins, headers={"Host": "phone"}, timeout=30) as phone,
            httpx.AsyncClient(base_url=self.desk, timeout=30) as desk,
        ):
            conversations = [await self._begin(hostaway, phone, case, copy) for copy, case in enumerate(CASES)]
            self.began = time.monotonic()
            somebody = asyncio.create_task(self._pull_plugs())
            messages = await asyncio.gather(
                *(self._write(hostaway, case, c, n) for n, (case, c) in enumerate(zip(CASES, conversations, strict=True)))
            )
            replies = await self._wait_for_answers(hostaway, conversations, messages, expected)
            took = self.now()
            somebody.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await somebody
            await asyncio.sleep(12)  # long enough for somebody who would answer a second time
            replies = await self._replies(hostaway, conversations, messages)
            calls = (await phone.get("/_standin/calls")).json()
            tables = (await airtable.get("/_standin/airtable")).json()
            events = (await hostaway.get("/_standin/hostaway/webhook-log")).json()["result"]
            failed_sends = (await hostaway.get("/_standin/hostaway/failed-sends")).json()["result"]
            health = (await desk.get("/health")).json()
        keys = [f"{conversation}-{message}" for conversation, message in zip(conversations, messages, strict=True)]
        judged = self._judge(expected, keys, replies, calls, tables, events)
        return judged | {"seconds": took, "taken_over": health["taken_over"], "failed_sends": failed_sends}

    @staticmethod
    async def _begin(hostaway: httpx.AsyncClient, phone: httpx.AsyncClient, case: dict[str, Any], copy: int) -> int:
        if lock := case.get("lock"):
            (await phone.put(f"/_standin/locks/{listing_id(case['home'], copy)}", json=lock)).raise_for_status()
        scene = {name: case[name] for name in ("home", "from", "at", "earlier") if name in case} | {"branch": copy}
        return int((await hostaway.post("/_standin/hostaway/conversations", json=scene)).raise_for_status().json()["result"]["id"])

    async def _write(self, hostaway: httpx.AsyncClient, case: dict[str, Any], conversation: int, number: int) -> int:
        await asyncio.sleep(self.guests_write_for * number / len(CASES))
        text = {"text": case["says"], "at": case["at"]}
        answer = await hostaway.post(f"/_standin/hostaway/conversations/{conversation}/guest", json=text)
        return int(answer.raise_for_status().json()["result"]["id"])

    async def _pull_plugs(self) -> None:
        """A worker dies in the middle of its work, and comes back some seconds later. Nobody knows when, or which one. When they took
        turns, no worker ever lived long enough for a step of sixteen seconds: whoever took it over was always one of the next to die."""
        workers, dice = await self.plugs.workers(), random.Random(12)
        while True:
            await asyncio.sleep(dice.uniform(2, 12))
            number = dice.randrange(len(workers))
            worker = workers[number]
            await self.plugs.kill(worker)
            self.killed.append(self.now())
            print(f"{self.now():6.1f} s  worker {number + 1} is dead", flush=True)
            await asyncio.sleep(3)
            await self.plugs.start(worker)
            if not self.n8n_restarted and self.now() > self.guests_write_for / 2:
                self.n8n_restarted = self.now()
                print(f"{self.now():6.1f} s  n8n starts again", flush=True)
                await self.plugs.restart_n8n()

    async def _replies(self, hostaway: httpx.AsyncClient, conversations: list[int], after: list[int]) -> list[list[str]]:
        messages = (await hostaway.get("/_standin/hostaway/messages")).json()["result"]
        since = dict(zip(conversations, after, strict=True))
        found: dict[int, list[str]] = {conversation: [] for conversation in conversations}
        for m in messages:
            if not m["isIncoming"] and m["id"] > since[m["conversationId"]]:
                found[m["conversationId"]].append(m["body"])
        return [*found.values()]

    async def _wait_for_answers(
        self, hostaway: httpx.AsyncClient, conversations: list[int], after: list[int], expected: list[Expected]
    ) -> list[list[str]]:
        shown = 0.0
        while True:
            replies = await self._replies(hostaway, conversations, after)
            missing = sum(len(got) < len(want.replies) for got, want in zip(replies, expected, strict=True))
            if self.now() > shown + 15:
                shown = self.now()
                print(f"{shown:6.1f} s  {len(replies) - missing} of {len(replies)} conversations are complete", flush=True)
            if not missing or self.now() > self.longest:
                return replies
            await asyncio.sleep(1)

    def _judge(
        self,
        expected: list[Expected],
        keys: list[str],
        replies: list[list[str]],
        calls: list[dict[str, Any]],
        tables: dict[str, list[dict[str, Any]]],
        events: list[dict[str, Any]],
    ) -> dict[str, Any]:
        wrong: list[str] = []
        lines = [record["fields"] for record in tables["Morning list"]]
        rung = Counter(call["reference"] for call in calls)
        right = 0
        for case, want, key, got in zip(CASES, expected, keys, replies, strict=True):
            if got != want.replies:
                wrong.append(f"{case['id']}: {len(got)} answers instead of {len(want.replies)}, or other ones: {got}")
            listed = sorted(line["About"] for line in lines if str(line["Conversation"]) == key.split("-")[0])
            if listed != want.morning:
                wrong.append(f"{case['id']}: the morning list has {listed} instead of {want.morning}")
            if bool(rung[key]) != bool(want.wake):
                wrong.append(f"{case['id']}: the phone has {'rung for nothing' if rung[key] else 'not rung'}")
            right += bool(got) and grade(case, Answer(got[0], bool(rung[key]), bool(listed))).right
        delivered = Counter(event["objectId"] for event in events if 200 <= event["responseStatus"] < 300)
        return {
            "guests": len(CASES),
            "exactly_right": len(CASES) - len({line.split(":")[0] for line in wrong}),
            "passed": right,
            "wrong": wrong,
            "workers_killed": self.killed,
            "n8n_restarted": self.n8n_restarted,
            "told_twice": sum(count > 1 for count in delivered.values()),
            "webhooks_failed": sum(not 200 <= event["responseStatus"] < 300 for event in events),
            "calls_needed": sum(bool(want.wake) for want in expected),
            "calls_rung": len(calls),
            # Whose worker was killed six times in a row, before Hostaway took the answer. In a real night that is an alarm. Here we did it.
            "stuck": sum(key.endswith("-stuck") for key in rung),
            "homes": 12 * len(CASES),
        }


async def record(address: str) -> None:
    """Farah says the same sentence in every conversation. How the AI passes it on is recorded here."""
    exam, file = load(RECORDINGS / "desk-exam-3.jsonl"), RECORDINGS / "desk-night.jsonl"
    recorder = Recorder(Live(address), file)
    recorder.kept |= exam
    for case, done in zip(CASES, await all_in_one_process(recorder), strict=True):
        if done.wake:
            print(f"{case['id']}: {done.replies[1]}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    ask = argparse.ArgumentParser()
    ask.add_argument("save", type=Path, nargs="?")
    ask.add_argument("--record")
    told = ask.parse_args()
    if told.record:
        return asyncio.run(record(told.record))
    sys.exit(tell(asyncio.run(Night(Docker()).play()), told.save))


def tell(result: dict[str, Any], save: Path | None) -> int:
    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    print("\n".join(result["wrong"]))
    print(json.dumps({name: value for name, value in result.items() if name != "wrong"}))
    enough = len(result["workers_killed"]) >= 10 and all(result[name] > 0 for name in ("taken_over", "told_twice", "failed_sends"))
    if not enough:
        print("Too little went wrong in this night to prove anything.")
    return 0 if not result["wrong"] and enough else 1


if __name__ == "__main__":
    main()
