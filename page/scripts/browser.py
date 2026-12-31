"""Runs in the browser before the desk does. Two libraries have no build for browsers yet, so two others stand in for them."""

import json
import sys
import types
from typing import Any

import msgpack
import orjson
import yaml

OPTIONS = """NON_STR_KEYS PASSTHROUGH_DATACLASS PASSTHROUGH_DATETIME PASSTHROUGH_ENUM PASSTHROUGH_UUID REPLACE_SURROGATES SERIALIZE_NUMPY
SERIALIZE_PYDANTIC PASSTHROUGH_SUBCLASS PASSTHROUGH_TUPLE NAIVE_UTC OMIT_MICROSECONDS UTC_Z SORT_KEYS DATETIME_AS_TIMESTAMP_EXT
PASSTHROUGH_BIG_INT"""


class Ext:
    __slots__ = ("data", "tag")

    def __init__(self, tag: int, data: bytes) -> None:
        self.tag, self.data = tag, data


class MsgpackEncodeError(TypeError): ...


class MsgpackDecodeError(ValueError): ...


def packb(content: Any, default: Any = None, option: int | None = None) -> bytes:
    """What LangGraph needs of ormsgpack, on top of msgpack. Tuples become lists, as ormsgpack does it."""

    def other(x: Any) -> Any:
        if type(x) is tuple:
            return list(x)
        packed = x if isinstance(x, Ext) else default(x) if default else None
        return msgpack.ExtType(packed.tag, packed.data) if isinstance(packed, Ext) else packed

    done: bytes = msgpack.packb(content, default=other, use_bin_type=True, strict_types=True)
    return done


def unpackb(packed: bytes, ext_hook: Any = None, option: int | None = None) -> Any:
    return msgpack.unpackb(packed, ext_hook=ext_hook or msgpack.ExtType, strict_map_key=False)


ormsgpack = types.ModuleType("ormsgpack")
for number, name in enumerate(OPTIONS.split()):
    setattr(ormsgpack, f"OPT_{name}", 1 << number)
for thing in (Ext, MsgpackEncodeError, MsgpackDecodeError, packb, unpackb):
    setattr(ormsgpack, thing.__name__, thing)
ormsgpack.__version__ = "1.12.0"  # type: ignore[attr-defined]
sys.modules["ormsgpack"], sys.modules["meteorjson"] = ormsgpack, orjson


async def sit_the_exam(run: Any, model: Any, small: Any, tell: Any) -> int:
    """The whole exam once more, in the visitor's browser. Every answer is graded here, too."""
    cases = yaml.safe_load((run.FOLDER / "exam" / "exam-3.yaml").read_text("utf-8"))
    ai, right = model.Recorded(model.load(run.RECORDINGS / "desk-exam-3.jsonl")), 0
    for case in cases:
        [result] = await run.sit([case], ai, small, chatbot=False, side_by_side=1)
        tell(json.dumps({"id": result["id"], "right": result["right"]}))
        right += result["right"]
    return right
