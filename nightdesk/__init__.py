"""The night desk: an AI agent that answers guests of holiday homes. The AI reads and writes, code decides."""

import os

# What was saved may only come back as plain data, never as Python objects. Whoever gets into Redis can't run anything here.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
