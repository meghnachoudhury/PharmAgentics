"""core-012 FR-003: one setting points every engine, and the tools an agent calls, at another DuckDB release.

`PHARMAGENTICS_DATABASE` names a release; a `Registry` asked for the default file opens it instead (a call that names its
own file keeps it). The scripted engine, the MCP session an agent's tools run in and the stdio subprocess an agent starts
all read through `Registry`, so the one setting reaches them. No model is called: the agent's tools are exercised directly.
"""
from __future__ import annotations

import asyncio
import importlib
import shutil
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "brand-briefing"))

from pharmagentics.mcp_server import RunSession  # noqa: E402
from pharmagentics.tools import DEFAULT_DB, Registry  # noqa: E402
from pharmagentics.tools.registry import DATABASE_VAR, active_database  # noqa: E402

pytestmark = pytest.mark.skipif(not DEFAULT_DB.exists(), reason="build local/pharmagentics.duckdb first")

QUESTION = "What changed in Great Lakes in the week of 2026-02-09, and why?"


@pytest.fixture(scope="module")
def variant(tmp_path_factory) -> Path:
    """A copy of the release with one marker changed: the manifest's fingerprint of the calendar and a territory weight."""
    path = tmp_path_factory.mktemp("variant") / "release.duckdb"
    shutil.copy(DEFAULT_DB, path)
    with duckdb.connect(str(path)) as con:
        con.execute("update metadata.import_manifest set sha256 = 'variant' where table_name = 'calendar'")
        con.execute("update raw.dim_territory set population_weight = 9.99 where territory_id = 'NEW_ENGLAND'")
    return path


def _weight(reg: Registry) -> float:
    return reg.scalar("select population_weight from raw.dim_territory where territory_id = 'NEW_ENGLAND'")


def test_unset_changes_nothing(monkeypatch):
    monkeypatch.delenv(DATABASE_VAR, raising=False)
    assert active_database(DEFAULT_DB) == DEFAULT_DB
    reg = Registry(DEFAULT_DB)
    try:
        assert _weight(reg) == 0.78
    finally:
        reg.close()


def test_the_default_file_is_replaced_and_a_named_file_is_kept(monkeypatch, variant, tmp_path):
    monkeypatch.setenv(DATABASE_VAR, str(variant))
    reg = Registry(DEFAULT_DB)
    try:
        assert _weight(reg) == 9.99
    finally:
        reg.close()
    own = tmp_path / "own.duckdb"
    shutil.copy(DEFAULT_DB, own)
    assert active_database(own) == own  # a call that names its own file keeps it
    reg = Registry(own)
    try:
        assert _weight(reg) == 0.78
    finally:
        reg.close()


def test_the_scripted_engine_reads_the_variant(monkeypatch, variant):
    from briefing_baseline import pipeline

    monkeypatch.delenv(DATABASE_VAR, raising=False)
    plain = pipeline.answer(QUESTION)["evidence"][0]["data_version"]
    monkeypatch.setenv(DATABASE_VAR, str(variant))
    other = pipeline.answer(QUESTION)["evidence"][0]["data_version"]
    assert plain != other


def test_the_agents_tools_read_the_variant(monkeypatch, variant):
    """The MCP session the agent's tools run in opens its Registry on the variant (no model, no subprocess)."""
    monkeypatch.setenv(DATABASE_VAR, str(variant))
    session = RunSession(DEFAULT_DB)
    try:
        text = session.open_run(QUESTION)
        with_variant = session.reg.data_version
        assert f"Data version {with_variant}" in text
        assert _weight(session.reg) == 9.99
    finally:
        session.close()
    monkeypatch.delenv(DATABASE_VAR)
    session = RunSession(DEFAULT_DB)
    try:
        session.open_run(QUESTION)
        assert session.reg.data_version != with_variant
    finally:
        session.close()


def test_the_agents_mcp_subprocess_inherits_the_setting(monkeypatch, variant):
    """Both ways an agent starts the MCP server pass the setting on, and the server it starts opens the variant."""
    investigate = importlib.import_module("briefing_agent.investigate")  # the package also exports a function of that name
    from briefing_lowcode import team

    monkeypatch.setenv(DATABASE_VAR, str(variant))
    for params in (investigate.server(), team._server()):
        assert params.env[DATABASE_VAR] == str(variant)
    monkeypatch.delenv(DATABASE_VAR)
    for params in (investigate.server(), team._server()):
        assert DATABASE_VAR not in params.env


def test_a_real_mcp_subprocess_opens_the_variant(monkeypatch, variant):
    """The stdio server an agent would start, run as the agent starts it, answers from the variant (a tool call, no model)."""
    investigate = importlib.import_module("briefing_agent.investigate")
    from mcp.client.client import Client

    monkeypatch.setenv(DATABASE_VAR, str(variant))

    async def call() -> str:
        async with Client(investigate.server()) as mcp:
            result = await mcp.call_tool("open_run", {"question": QUESTION})
            return "\n".join(getattr(c, "text", "") for c in result.content)

    text = asyncio.run(call())
    reg = Registry(variant)
    try:
        assert f"Data version {reg.data_version}" in text
    finally:
        reg.close()
