"""Keeps the state of every conversation in Redis, so that another worker can go on where one died.

LangGraph has a saver of its own for Redis, but that one needs two extra modules in the server. The desk only ever goes on from the last
step, so one hash for each conversation is enough, and it works on any Redis.
"""

from collections.abc import AsyncIterator, Sequence
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    get_checkpoint_metadata,
)
from redis.asyncio import Redis

TWO_DAYS = 2 * 24 * 3600


class RedisMemory(BaseCheckpointSaver[str]):
    def __init__(self, redis: Redis) -> None:
        super().__init__()
        self.redis = redis

    @staticmethod
    def _name(config: RunnableConfig) -> str:
        where = config["configurable"]
        return f"desk:thread:{where['thread_id']}:{where.get('checkpoint_ns', '')}"

    async def _fields(self, name: str) -> dict[bytes, bytes]:
        return cast(dict[bytes, bytes], await self.redis.hgetall(name))

    def _pack(self, value: Any) -> bytes:
        kind, content = self.serde.dumps_typed(value)
        return kind.encode() + b"\0" + content

    def _unpack(self, packed: bytes) -> Any:
        kind, _, content = packed.partition(b"\0")
        return self.serde.loads_typed((kind.decode(), content))

    async def aput(
        self, config: RunnableConfig, checkpoint: Checkpoint, metadata: CheckpointMetadata, new_versions: ChannelVersions
    ) -> RunnableConfig:
        """Replaces the last step with this one. What the last one still had to write is done, so it goes, too."""
        name, where = self._name(config), config["configurable"]
        old = [field for field in await self._fields(name) if field.startswith(b"write:")]
        async with self.redis.pipeline(transaction=True) as together:
            if old:
                together.hdel(name, *old)
            together.hset(name, "step", self._pack([checkpoint, get_checkpoint_metadata(config, metadata), where.get("checkpoint_id")]))
            together.expire(name, TWO_DAYS)
            await together.execute()
        return self._config(where, checkpoint["id"])

    async def aput_writes(self, config: RunnableConfig, writes: Sequence[tuple[str, Any]], task_id: str, task_path: str = "") -> None:
        """What a single task has finished, before the whole step is. All of it at once: half of it would count as a finished task."""
        name, step = self._name(config), config["configurable"]["checkpoint_id"]
        async with self.redis.pipeline(transaction=True) as together:
            for index, (channel, value) in enumerate(writes):
                place = WRITES_IDX_MAP.get(channel, index)
                field, packed = f"write:{step}:{task_path}:{task_id}:{place}", self._pack([task_id, channel, value])
                if place < 0:
                    together.hset(name, field, packed)
                else:
                    together.hsetnx(name, field, packed)
            await together.execute()

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        where, saved = config["configurable"], await self._fields(self._name(config))
        if b"step" not in saved:
            return None
        checkpoint, metadata, parent = self._unpack(saved[b"step"])
        if where.get("checkpoint_id", checkpoint["id"]) != checkpoint["id"]:
            return None
        begin = f"write:{checkpoint['id']}:".encode()
        writes = [self._unpack(saved[field]) for field in sorted(saved) if field.startswith(begin)]
        return CheckpointTuple(
            config=self._config(where, checkpoint["id"]),
            checkpoint=checkpoint,
            metadata=metadata,
            parent_config=self._config(where, parent) if parent else None,
            pending_writes=[(task, channel, value) for task, channel, value in writes],
        )

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        if config and (last := await self.aget_tuple(config)):
            yield last

    async def adelete_thread(self, thread_id: str) -> None:
        async for name in self.redis.scan_iter(match=f"desk:thread:{thread_id}:*"):
            await self.redis.delete(name)

    @staticmethod
    def _config(where: dict[str, Any], step: str) -> RunnableConfig:
        return {"configurable": {"thread_id": where["thread_id"], "checkpoint_ns": where.get("checkpoint_ns", ""), "checkpoint_id": step}}
