"""The stand-ins have to be as strict as the documentation of the real services says."""

import asyncio
from typing import Any

import httpx
import pytest

from standins import airtable, doors_and_phone, hostaway
from standins.world import Locks


def client(app: Any, url: str, token: str = "") -> httpx.AsyncClient:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url, headers=headers)


async def signed_in(service: hostaway.Hostaway) -> httpx.AsyncClient:
    guest = client(hostaway.app(service), "https://api.hostaway.com")
    form = {"grant_type": "client_credentials", "client_id": "10450", "client_secret": "standin-secret", "scope": "general"}
    token = (await guest.post("/v1/accessTokens", data=form)).json()["access_token"]
    guest.headers["Authorization"] = f"Bearer {token}"
    return guest


async def test_nobody_gets_in_without_a_token() -> None:
    service = hostaway.Hostaway()
    assert (await client(hostaway.app(service), "https://api.hostaway.com").get("/v1/reservations")).status_code == 403


async def test_a_booking_looks_like_the_documented_one() -> None:
    api = await signed_in(hostaway.Hostaway())
    found = (await api.get("/v1/reservations", params={"listingId": 71003})).json()
    assert found["status"] == "success"
    unpaid = next(r for r in found["result"] if r["id"] == 5105)
    assert (unpaid["isPaid"], unpaid["remainingBalance"], unpaid["checkInTime"]) == (0, 240, 15)


async def test_every_copy_of_the_street_has_its_own_numbers() -> None:
    api = await signed_in(hostaway.Hostaway())
    assert (await api.get("/v1/listings/71407")).json()["result"]["name"] == "Lantern House"
    assert (await api.get("/v1/reservations/45113")).json()["result"]["listingMapId"] == 71407
    assert (await api.get("/v1/listings/71413")).status_code == 404


async def test_the_calendar_shows_who_is_there_only_when_asked() -> None:
    api = await signed_in(hostaway.Hostaway())
    path = "/v1/listings/71004/calendar?startDate=2026-12-11&endDate=2026-12-12"
    assert [day["reservations"] for day in (await api.get(path)).json()["result"]] == [[], []]
    days = (await api.get(path + "&includeResources=1")).json()["result"]
    assert [day["reservations"][0]["id"] for day in days] == [5107, 5108]


async def test_only_thirty_messages_a_minute() -> None:
    service = hostaway.Hostaway()
    api = await signed_in(service)
    thread = (await api.post("/_standin/hostaway/conversations", json={"home": 7, "from": 5113, "at": "02:14"})).json()["result"]["id"]
    await api.post(f"/_standin/hostaway/conversations/{thread}/guest", json={"text": "Hello?", "at": "02:14"})
    answers = [await api.post(f"/v1/conversations/{thread}/messages", json={"body": f"Answer {n}"}) for n in range(31)]
    assert [a.status_code for a in answers] == [200] * 30 + [429]
    assert answers[-1].headers["X-RateLimit-Applied"] == "endpoint"
    assert int(answers[-1].headers["X-RateLimit-Retry-After"]) > 1_700_000_000
    assert (await api.get(f"/v1/conversations/{thread}/messages")).status_code == 200


@pytest.mark.parametrize(("statuses", "calls"), [([200], 1), ([503, 503, 200], 3), ([503] * 9, 4), ([401, 200], 1)])
async def test_a_webhook_is_tried_again_only_when_that_can_help(statuses: list[int], calls: int) -> None:
    seen: list[dict[str, Any]] = []

    async def desk(event: dict[str, Any]) -> int:
        seen.append(event)
        return statuses[len(seen) - 1]

    service = hostaway.Hostaway(hostaway.Settings(pauses=(0, 0, 0), every_nth_twice=0), webhook=desk)
    api = await signed_in(service)
    thread = (await api.post("/_standin/hostaway/conversations", json={"home": 7, "from": 5113, "at": "02:14"})).json()["result"]["id"]
    await api.post(f"/_standin/hostaway/conversations/{thread}/guest", json={"text": "Hello?", "at": "02:14"})
    await asyncio.gather(*service.deliveries)
    assert len(seen) == calls
    assert (seen[0]["event"], seen[0]["data"]["body"], seen[0]["data"]["date"]) == ("message.received", "Hello?", "2026-12-11 18:14:00")


async def test_airtable_creates_and_updates_and_never_doubles() -> None:
    service = airtable.Airtable(requests_a_second=50)
    api = client(airtable.app(service), "https://api.airtable.com", service.token)
    path = f"/v0/{airtable.BASE}/Morning list"
    record = {"fields": {"Key": "90001", "Question": "Is there a cot?", "Answer": ""}}
    body = {"performUpsert": {"fieldsToMergeOn": ["Key"]}, "records": [record]}
    first, second = (await api.patch(path, json=body)).json(), (await api.patch(path, json=body)).json()
    assert (len(first["createdRecords"]), second["createdRecords"], len(second["updatedRecords"])) == (1, [], 1)
    assert "Answer" not in first["records"][0]["fields"]
    by_id = f"/v0/{airtable.BASE}/tblMorningList000"
    assert len((await api.get(by_id, params={"filterByFormula": "{Key}='90001'"})).json()["records"]) == 1
    assert (await api.get(path, params={"filterByFormula": "SEARCH('x', {Key})"})).status_code == 422


async def test_airtable_closes_for_thirty_seconds_after_too_many_requests() -> None:
    now = [1000.0]
    service = airtable.Airtable(clock=lambda: now[0])
    api = client(airtable.app(service), "https://api.airtable.com", service.token)
    path = f"/v0/{airtable.BASE}/Duty"
    assert [(await api.get(path)).status_code for _ in range(6)] == [200] * 5 + [429]
    now[0] += 29
    assert (await api.get(path)).status_code == 429
    now[0] += 2
    assert (await api.get(path)).json()["records"][0]["fields"]["Name"] == "Farah"


async def test_a_lock_reports_what_a_test_set() -> None:
    api = client(doors_and_phone.app(Locks(), doors_and_phone.Phone()), "http://doors")
    assert (await api.get("/locks/71007")).json()["online"] is True
    await api.put("/_standin/locks/71007", json={"battery": 0, "since": "23:40"})
    assert (await api.get("/locks/71007")).json() == {"battery": 0, "online": False, "last_seen": "2026-12-11T23:40:00+08:00"}
    assert (await api.get("/locks/71099")).status_code == 404


async def test_the_phone_gives_the_answer_back() -> None:
    answers: list[tuple[str, dict[str, Any]]] = []

    async def give_back(address: str, content: dict[str, Any]) -> None:
        answers.append((address, content))

    phone = doors_and_phone.Phone(answer=give_back)
    api = client(doors_and_phone.app(Locks(), phone), "http://doors")
    await api.post("/calls", json={"to": "+60 00-555 0100", "text": "Gas at number 4", "answer_to": "http://n8n/resume/1"})
    await api.post("/_standin/calls/1/answer", json={"answer": "On my way."})
    assert answers == [("http://n8n/resume/1", {"answer": "On my way."})]
