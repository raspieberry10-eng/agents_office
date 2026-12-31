"""The office's link to an MCP memory server: where each agent's standing job is remembered.

Only entries tagged TAG are read or changed. Anything else stored on the server is never touched.
"""
import json
import os
import urllib.request

from . import errors

TAG = "agentic-office-job"


def enabled():
    return bool(os.getenv("EREINT_MCP_URL") and os.getenv("EREINT_MCP_TOKEN"))


def _post(body, session):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "User-Agent": "agentic-office", "Authorization": f"Bearer {os.getenv('EREINT_MCP_TOKEN')}", **session}
    request = urllib.request.Request(os.getenv("EREINT_MCP_URL"), json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=10) as reply:
        if reply.headers.get("Mcp-Session-Id"):
            session["Mcp-Session-Id"] = reply.headers["Mcp-Session-Id"]
        text = reply.read().decode()
        if "event-stream" in reply.headers.get("Content-Type", ""):
            text = [line[5:] for line in text.splitlines() if line.startswith("data:")][-1]
    return json.loads(text) if "id" in body else None


def call(tool, arguments):
    """One tool of the server. Returns its text answer."""
    if not enabled():
        raise RuntimeError("the memory server is not connected: set EREINT_MCP_URL and EREINT_MCP_TOKEN")
    session = {}
    try:
        _post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18",
               "capabilities": {}, "clientInfo": {"name": "agentic-office", "version": "1.0"}}}, session)
        _post({"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
        answer = _post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                        "params": {"name": tool, "arguments": arguments}}, session)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError("the memory server sign-in has expired: sign in again") from e
        raise
    result = answer.get("result") or {}
    text = " ".join(part.get("text", "") for part in result.get("content", []))
    if answer.get("error") or result.get("isError"):
        raise RuntimeError(str(answer.get("error") or text)[:200])
    return text


def jobs():
    """{agent id: its standing job}. Empty when the server is not connected or does not answer."""
    if not enabled():
        return {}
    try:
        found = json.loads(call("list_memories", {"tag": TAG}))["memories"]
        return {m["memory_key"][len(TAG) + 1:]: str(m["content"])[:300] for m in found
                if m["memory_key"].startswith(TAG + "-")}
    except Exception as e:  # the office works without it
        errors.record("reading the agents' jobs", e)
        return {}


def save_job(agent, job):
    """Remember one agent's job. An empty job is forgotten."""
    key, job = f"{TAG}-{agent}", " ".join(str(job).split())[:300]
    if job:
        call("create_memory", {"key": key, "content": job, "tag": TAG})
    elif agent in jobs():
        call("forget_memory", {"key": key})
