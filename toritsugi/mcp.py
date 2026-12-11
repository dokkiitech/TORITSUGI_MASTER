from __future__ import annotations

import json

from . import __version__

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
INSTRUCTIONS = ("Toritsugi Master keeps busy blocks in sync across the owner's Google calendars. "
                "Use these tools to read the owner's calendars across all connected Google accounts.")


class Tool:
    def __init__(self, name, title, description, schema, run):
        self.name, self.title, self.description, self.schema, self.run = name, title, description, schema, run

    def listing(self):
        return {"name": self.name, "title": self.title, "description": self.description, "inputSchema": self.schema,
                "annotations": {"readOnlyHint": True, "openWorldHint": False}}


def sync_status(state, arguments):
    return {
        "accounts": [{"calendar_id": a["calendar_id"], "label": a.get("label") or None, "status": a.get("status")}
                     for a in state["accounts"]],
        "sync_every_minutes": state["settings"]["sync_every"],
        "last_sync": state["sync"].get("last_run"),
        "last_error": state["sync"].get("last_error"),
        "timezone": state["settings"]["timezone"],
    }


TOOLS = [
    Tool("get_sync_status", "Sync status",
         "Lists the connected Google calendars with their status, and when Toritsugi Master last synced them.",
         {"type": "object", "properties": {}, "additionalProperties": False}, sync_status),
]


def result(ident, value):
    return {"jsonrpc": "2.0", "id": ident, "result": value}


def error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def handle(message, state, tools=TOOLS):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid request")
    method, ident, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        return result(ident, {
            "protocolVersion": asked if asked in VERSIONS else VERSIONS[1],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "toritsugi-master", "title": "Toritsugi Master", "version": __version__},
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return result(ident, {})
    if method == "tools/list":
        return result(ident, {"tools": [t.listing() for t in tools]})
    if method == "tools/call":
        tool = next((t for t in tools if t.name == params.get("name")), None)
        if tool is None:
            return error(ident, -32602, f"Unknown tool: {params.get('name')}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return error(ident, -32602, "arguments must be an object")
        try:
            value = tool.run(state, arguments)
        except ValueError as exc:
            return result(ident, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        return result(ident, {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
                              "structuredContent": value, "isError": False})
    return error(ident, -32601, f"Method not found: {method}")
