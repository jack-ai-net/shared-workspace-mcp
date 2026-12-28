"""Two separate MCP clients against the real server process, over HTTP."""

import asyncio
import os
import socket
import subprocess
import sys
import time

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

TOKEN = "t" * 32


@pytest.fixture
def url(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "SHARED_WORKSPACE_ROOT": str(tmp_path), "SHARED_WORKSPACE_TOKEN": TOKEN, "SHARED_WORKSPACE_PORT": str(port)}
    server = subprocess.Popen([sys.executable, "-m", "shared_workspace_mcp.server"], env=env)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.1).close()
                break
            except OSError:
                time.sleep(0.1)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        server.terminate()
        server.wait(10)


def call(url, tool, **arguments):
    async def run():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {TOKEN}"}) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                assert len((await client.list_tools()).tools) == 7
                return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def test_one_client_continues_what_another_saved(url):
    call(url, "save_handoff", project="حملة العيد", source="chatgpt", summary="اخترنا الفكرة")
    answer = call(url, "get_handoff", project="حملة العيد").structured_content
    assert "اخترنا الفكرة" in answer["content"]
    call(url, "save_handoff", project="حملة العيد", source="claude", summary="كتبت النص")
    answer = call(url, "get_handoff", project="حملة العيد").structured_content
    assert "source: \"claude\"" in answer["content"] and len(answer["other_handoff_ids"]) == 1


def test_errors_tell_the_model_what_to_do(url):
    result = call(url, "get_handoff", project="missing")
    assert result.is_error and "Projects: none yet" in result.content[0].text


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": TOKEN}])
def test_no_token_no_access(url, header):
    assert httpx2.post(url, json={}, headers=header).status_code == 401


def test_unknown_host_is_refused(url):
    headers = {"Authorization": f"Bearer {TOKEN}", "Host": "evil.example", "Accept": "application/json"}
    assert httpx2.post(url, json={}, headers=headers).status_code == 421


def test_short_token_stops_the_server(tmp_path):
    env = {**os.environ, "SHARED_WORKSPACE_ROOT": str(tmp_path), "SHARED_WORKSPACE_TOKEN": "short"}
    result = subprocess.run([sys.executable, "-m", "shared_workspace_mcp.server"], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode != 0 and "at least 32" in result.stderr


def test_old_setting_names_are_refused(tmp_path):
    env = {**os.environ, "STUDIO_HUB_ROOT": str(tmp_path), "SHARED_WORKSPACE_TOKEN": TOKEN}
    result = subprocess.run([sys.executable, "-m", "shared_workspace_mcp.server"], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode != 0 and "renamed" in result.stderr


def test_every_tool_states_all_four_hints(url):
    async def run():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {TOKEN}"}) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                return (await client.list_tools()).tools

    for tool in asyncio.run(run()):
        hints = tool.annotations
        stated = [hints.read_only_hint, hints.destructive_hint, hints.idempotent_hint, hints.open_world_hint]
        assert all(isinstance(hint, bool) for hint in stated), tool.name
