"""Stands in for Airtable's Web API: reading, creating and updating records in the three tables of the night."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from standins.limits import Window
from standins.world import HOMES

BASE = "appKelpLaneNight0"
DUTY, LIST, WAKES = "Duty", "Morning list", "Wake-ups"
# "Table names and table ids can be used interchangeably."
TABLES = {"tblDuty0000000000": DUTY, "tblMorningList000": LIST, "tblWakeUps0000000": WAKES}


@dataclass
class Airtable:
    token: str = "standin-token"
    requests_a_second: int = 5
    clock: Callable[[], float] = time.time
    tables: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    count: int = 0
    closed_until: float = 0

    def __post_init__(self) -> None:
        self.window = Window(self.requests_a_second, 1, self.clock)
        duty = HOMES["on_duty"]
        self.tables = {DUTY: [], LIST: [], WAKES: []}
        self.create(DUTY, {"Name": duty["name"], "Phone": duty["phone"], "Until": duty["until"], "On duty": 1})

    def create(self, table: str, fields: dict[str, Any]) -> dict[str, Any]:
        self.count += 1
        created = datetime.fromtimestamp(self.clock(), UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        record = {"id": f"rec{self.count:014d}", "createdTime": created, "fields": _filled(fields)}
        self.tables[table].append(record)
        return record

    def upsert(self, table: str, fields: dict[str, Any], merge_on: list[str]) -> tuple[dict[str, Any], bool]:
        """Updates the record that has the same values in the given fields, or creates one."""
        for record in self.tables[table]:
            if all(record["fields"].get(name) == fields.get(name) for name in merge_on):
                record["fields"] = _filled(record["fields"] | fields)
                return record, False
        return self.create(table, fields), True


def _filled(fields: dict[str, Any]) -> dict[str, Any]:
    """Airtable leaves empty fields out of its answers."""
    return {name: value for name, value in fields.items() if value not in ("", None, [], False)}


def matches(fields: dict[str, Any], formula: str) -> bool:
    """The few formulas that the night desk needs: {Field}='text', {Field}=1, and AND(…) around them."""
    if inner := re.fullmatch(r"AND\((.*)\)", formula.strip()):
        return all(matches(fields, part) for part in inner[1].split(","))
    if not (parts := re.fullmatch(r"\{([^}]+)\}\s*=\s*(?:'([^']*)'|\"([^\"]*)\"|(\d+))", formula.strip())):
        raise ValueError(formula)
    name, single, double, number = parts.groups()
    return bool(fields.get(name) == (int(number) if number else single if single is not None else double))


def app(airtable: Airtable) -> FastAPI:
    api = FastAPI(title="Stand-in for Airtable")

    def error(status: int, kind: str, message: str) -> JSONResponse:
        return JSONResponse({"error": {"type": kind, "message": message}}, status)

    @api.middleware("http")
    async def limits_and_token(request: Request, call_next: Callable[[Request], Any]) -> Any:
        if not request.url.path.startswith("/v0/"):
            return await call_next(request)
        now = airtable.clock()
        room, _, _ = airtable.window.take(BASE)
        if now < airtable.closed_until or not room:
            # "You will receive a 429 status code and will need to wait 30 seconds before subsequent requests will succeed."
            airtable.closed_until = max(airtable.closed_until, now + 30 if not room else 0)
            return error(429, "RATE_LIMIT_REACHED", "Rate limit exceeded. Please try again later")
        if request.headers.get("authorization") != f"Bearer {airtable.token}":
            return error(401, "AUTHENTICATION_REQUIRED", "Authentication required")
        return await call_next(request)

    @api.get("/v0/{base}/{table}")
    async def list_records(base: str, table: str, request: Request) -> JSONResponse:
        table = TABLES.get(table, table)
        if base != BASE or table not in airtable.tables:
            return JSONResponse({"error": "NOT_FOUND"}, 404)
        query, found = request.query_params, airtable.tables[table]
        if formula := query.get("filterByFormula"):
            try:
                found = [record for record in found if matches(record["fields"], formula)]
            except ValueError:
                return error(422, "INVALID_FILTER_BY_FORMULA", "The formula for filtering records is invalid.")
        found = found[: int(query.get("maxRecords", len(found)))]
        start, size = int(query.get("offset", "0")), min(int(query.get("pageSize", 100)), 100)
        more = {"offset": str(start + size)} if start + size < len(found) else {}
        return JSONResponse({"records": found[start : start + size]} | more)

    @api.post("/v0/{base}/{table}")
    async def create_records(base: str, table: str, request: Request) -> JSONResponse:
        table = TABLES.get(table, table)
        if base != BASE or table not in airtable.tables:
            return JSONResponse({"error": "NOT_FOUND"}, 404)
        content = await request.json()
        if "records" not in content:
            return JSONResponse(airtable.create(table, content.get("fields", {})))
        if len(content["records"]) > 10:
            return error(422, "INVALID_REQUEST_UNKNOWN", "Invalid request: at most 10 records")
        return JSONResponse({"records": [airtable.create(table, record["fields"]) for record in content["records"]]})

    @api.patch("/v0/{base}/{table}")
    async def update_records(base: str, table: str, request: Request) -> JSONResponse:
        table = TABLES.get(table, table)
        if base != BASE or table not in airtable.tables:
            return JSONResponse({"error": "NOT_FOUND"}, 404)
        content = await request.json()
        merge_on = content.get("performUpsert", {}).get("fieldsToMergeOn", [])
        if len(content["records"]) > 10 or not (1 <= len(merge_on) <= 3):
            return error(422, "INVALID_REQUEST_UNKNOWN", "Invalid request: check the records and fieldsToMergeOn")
        done = [airtable.upsert(table, record["fields"], merge_on) for record in content["records"]]
        return JSONResponse(
            {
                "records": [record for record, _ in done],
                "createdRecords": [record["id"] for record, new in done if new],
                "updatedRecords": [record["id"] for record, new in done if not new],
            }
        )

    @api.get("/_standin/airtable")
    async def everything() -> JSONResponse:
        return JSONResponse(airtable.tables)

    return api
