"""Stage 4 for build 3: one MCP session per run, a bounded Magentic team per approved story (brief-002
FR-006 to FR-017). Depth two; the no-repeat ledger is on; code closes any story the team left open."""
from __future__ import annotations

import asyncio
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path

from agent_framework import Agent, MCPStdioTool
from agent_framework.orchestrations import MagenticBuilder
from mcp.client.stdio import StdioServerParameters

from pharmagentics.llm import REPO_ROOT, chat_client, chat_options
from pharmagentics.mcp_server import AGENT_TOOLS
from pharmagentics.tools.definition import Definition, prompt_words
from pharmagentics.tracing import finish, span

from briefing_lowcode.team import RunLog, _call, _model_failure, _output_text  # build 2's middleware and helpers

from . import trace

HERE = Path(__file__).resolve().parent
ORD = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


def server() -> StdioServerParameters:
    """The MCP server on stdio with build 3's no-repeat ledger on."""
    env = {**{k: v for k, v in os.environ.items() if k in ("SYSTEMROOT", "PATH")},
           "PYTHONPATH": str(REPO_ROOT / "src"), "PHARMAGENTICS_MCP_NO_REPEAT": "1",
           **{k: v for k, v in os.environ.items() if k == "PHARMAGENTICS_DATABASE"}}  # a variant release reaches the tools too
    return StdioServerParameters(command=sys.executable, args=["-m", "pharmagentics.mcp_server"], env=env, cwd=str(REPO_ROOT))


def _read(rel: str) -> str:
    return (HERE / rel).read_text(encoding="utf-8")


def wall_scale() -> float:
    """The wall-clock caps in agent.yaml are tuned for a GPU. A CPU host sets PHARMAGENTICS_AGENT_WALL_SCALE to
    stretch them, so slow is not mistaken for stuck (a capped story would close with drivers untested)."""
    try:
        return max(1.0, float(os.environ.get("PHARMAGENTICS_AGENT_WALL_SCALE", "1")))
    except ValueError:
        return 1.0


# The framework's own limits (agent.yaml `caps`) end a team with a message, not an error: the team's last output reads
# "Workflow terminated due to reaching maximum round count." (or "reset count."). A team that stalls past `max_stall_count`
# is reset and replanned, which counts as a reset, so a stalled team ends on the reset message: "resets" covers both.
_FRAMEWORK_CAP = re.compile(r"^Workflow terminated due to reaching maximum (\w+) count", re.I)
_UNTESTED = re.compile(r"Not tested: ([a-z, ]+)\.")


def framework_cap(result) -> str | None:
    """Why the framework stopped the team: "rounds" or "resets" when it hit its limit, else None. Reads the team's last
    output, as the low-code build does."""
    try:
        text = _output_text(result.get_outputs())
    except Exception:  # noqa: BLE001 - a result with no readable output is no evidence of a cap
        return None
    m = _FRAMEWORK_CAP.match(text.strip())
    return {"round": "rounds", "reset": "resets"}.get(m.group(1).lower(), m.group(1).lower() + "s") if m else None


def unrun_checks(section: str, hypotheses: list[str]) -> list[str]:
    """The drivers the plan asked to test (its hypotheses, and always data) that the story closed without testing. Code reads
    them from the closed story's own "Not tested:" line, so it holds however the team ended: a cap, a stall, or a team that
    simply said it was done."""
    m = _UNTESTED.search(section or "")
    left = [d.strip() for d in m.group(1).split(",")] if m else []
    planned = set(hypotheses) | {"data"}
    return [d for d in left if d in planned]


def story_task(card: dict, hypotheses: list[str], definition: dict | None = None, brand_id: str = "BXA") -> str:
    t = card["territory"]
    order = ", ".join(hypotheses)
    return (f"Investigate one story for the weekly {brand_id} brief.\nStory: {card['title']} (territory ID {t}).\n"
            f"Plan's hypothesis order: {order}.\n"
            f"Data Forensics first: check_data({t}). Then the Driver Investigator tests the other drivers in that "
            f"order with check_access, check_promotion, check_supply or check_competitor on {t}, one call each, "
            f"and closes the story with story_confidence({t}). Stop once story_confidence has closed it."
            + (f"\nThe brief counts like this:\n{prompt_words(Definition.coerce(definition, None))}" if definition else ""))


async def _team(cfg: dict, spec: str, mcp, task: str, log: RunLog, wall: float, brand_id: str = "BXA") -> str | None:
    """Run one story's team; return why it stopped early (wall_clock, model_error, rounds, resets), or None."""
    chat, opts = chat_client(spec), chat_options(spec, cache=True)  # the team loops over tool calls: cache the prompt
    async with AsyncExitStack() as stack:
        participants = []
        for p in cfg["participants"]:
            tool = MCPStdioTool(name=f"pharmagentics_{p['tools']}", mcp_client=mcp, allowed_tools=AGENT_TOOLS[p["tools"]],
                                load_prompts=False)
            await stack.enter_async_context(tool)
            participants.append(Agent(client=chat, name=p["name"], description=" ".join(p["description"].split()),
                                      instructions=_read(p["instructions"]), tools=tool, default_options=opts,
                                      middleware=log.for_agent(p["name"])))
        manager = Agent(client=chat, name="manager", instructions=_read(cfg["prompts"]["manager"]).replace("{brand}", brand_id),
                        default_options=opts, middleware=[log.chat("manager")])
        workflow = MagenticBuilder(participants=participants, manager_agent=manager,
                                   final_answer_prompt=_read(cfg["prompts"]["story_done"]), **cfg["caps"]).build()
        try:
            result = await asyncio.wait_for(workflow.run(task), timeout=wall)
            return framework_cap(result)
        except asyncio.TimeoutError:
            return "wall_clock"
        except Exception as exc:  # a failed model request is a defined exit; anything else is a run error
            if not _model_failure(exc):
                raise
            return "model_error"


async def investigate(cfg: dict, spec: str, mcp, plan: dict, order: list[str], log: RunLog) -> tuple[list[dict], list[dict]]:
    """Each approved story in P1's (or the manager's) order. Returns the story sections and per-story notes."""
    by_id = {c["id"]: c for c in plan["stories"]}
    brand_id = plan.get("brand_id", "BXA")
    started, stories, notes, n = time.time(), [], [], 0
    scale = wall_scale()
    for sid in order:
        card = by_id[sid]
        if card["kind"] in ("cut", "continuing"):  # cut and continuing cards are built by code at memo_close (brief-010)
            continue
        if card["kind"] == "competitor":
            text = await _call(mcp, "competitor_section", lead=f"Story {ORD[n + 1]}: competitor Metacora")
            if text:  # an empty section is no story, so it is no event (the scripted engine's `if comp`)
                await trace.note(log, "Check the competitor", text, tool="competitor_section", story=sid,
                                 summary="Code wrote the competitor Metacora story from the shared basket figures.")
                n += 1
                stories.append({"id": sid, "n": n, "section": text})
            continue
        n += 1
        left = cfg["run_wall_seconds"] * scale - (time.time() - started)
        capped = "run_cap" if left < 20 else None
        if log.events is not None:
            log.events.story = sid
        with span(f"story_{n}_{card['territory']}", inputs={"story": sid, "hypotheses": card["manager"]["hypotheses"]}) as sp:
            if not capped:
                if log.events is not None:
                    log.events.defer = True  # recording adds no MCP round trip to the story's wall clock
                try:
                    capped = await _team(cfg, spec, mcp, story_task(card, card["manager"]["hypotheses"], plan.get("definition"), brand_id), log,
                                         min(cfg["story_wall_seconds"] * scale, left), brand_id)
                finally:
                    if log.events is not None:
                        log.events.defer = False
                        await log.events.resolve()  # fill the story's summaries now, outside the timed section
            section = await _call(mcp, "story_section", territory=card["territory"], n=n)  # code closes the story
            unrun = unrun_checks(section, card["manager"]["hypotheses"])
            planned = len(set(card["manager"]["hypotheses"]) | {"data"})
            if unrun and not capped:
                capped = "checks_missing"  # no cap fired, yet planned checks never ran: the story closed short, so say so
            await trace.note(log, "Close the story", section, tool="story_section", args={"territory": card["territory"]},
                             verdict="done", summary=trace.confidence(section) + (f" The team stopped early ({capped})." if capped else ""))
            finish(sp, {"capped": capped, "section": section})
        stories.append({"id": sid, "n": n, "section": section, "territory": card["territory"]})
        notes.append({"story": sid, "capped": capped, "planned_checks": planned, "unrun_checks": unrun})
    if log.events is not None:
        log.events.story = None
    return stories, notes
