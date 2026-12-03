"""Model options for the Forecast lane. With local Ollama (Qwen 3 4B until the designs are set): keep the model loaded
between steps, so a question does not pay the load time again, and use a context that fits an 8 GB Mac's GPU (8192
tokens), larger only when a long report prompt needs it. Hosted models get the shared defaults unchanged."""
from __future__ import annotations

import asyncio
import inspect
import os

from pharmagentics.llm import chat_options

KEEP_ALIVE = os.environ.get("FORECAST_OLLAMA_KEEP_ALIVE", "30m")
BASE_CTX = int(os.environ.get("FORECAST_OLLAMA_NUM_CTX", "8192"))
MAX_CTX = int(os.environ.get("FORECAST_OLLAMA_MAX_CTX", "16384"))


def options(spec: str, prompt_chars: int = 0) -> dict:
    """chat_options for `spec`, tuned for local Ollama; `prompt_chars` lets a long prompt get a larger context."""
    opts = dict(chat_options(spec))
    if spec.startswith("ollama:"):
        need = prompt_chars // 3 + 2048  # about three characters a token, plus room for the answer
        ctx = BASE_CTX
        while ctx < need and ctx < MAX_CTX:
            ctx *= 2
        opts.update(num_ctx=min(ctx, MAX_CTX), keep_alive=KEEP_ALIVE)
    return opts


def run_closing(client, coro, seconds: float):
    """Run one model call on its own event loop, with a wall-clock cap, and close the model client before that loop
    ends. A hosted client (Haiku) left open is closed later by the garbage collector on a dead loop, which logs
    "Event loop is closed" on every call."""
    async def go():
        try:
            return await asyncio.wait_for(coro, timeout=seconds)
        finally:
            await close_client(client)
    return asyncio.run(go())


async def close_client(client) -> None:
    close = getattr(client, "close", None)
    if close is None:
        return
    try:
        done = close()
        if inspect.isawaitable(done):
            await done
    except Exception:  # closing is tidying up; it never fails an answer
        pass
