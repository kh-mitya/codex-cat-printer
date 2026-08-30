#!/usr/bin/env python3
"""Dependency-free STDIO MCP server for Cat/Meow BLE thermal printers."""

import argparse
import json
import os
import subprocess
import sys
from typing import Any, Dict, Optional


SERVER_NAME = "cat-printer"
SERVER_VERSION = "1.2.0"


def object_schema(properties: Dict[str, Any], required=None) -> Dict[str, Any]:
    schema: Dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        schema["required"] = required
    return schema


def printer_property() -> Dict[str, Any]:
    return {
        "type": "string",
        "maxLength": 160,
        "description": "Optional Bluetooth name or identifier (CoreBluetooth UUID on macOS, MAC address on Linux). Omit to auto-select a single compatible printer.",
    }


TOOLS = [
    {
        "name": "list_printers",
        "description": "List nearby likely-compatible Cat/Meow BLE thermal printers without connecting or consuming paper.",
        "inputSchema": object_schema({}),
        "annotations": {
            "title": "List pocket printers",
            "readOnlyHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "printer_status",
        "description": "Check whether a compatible Cat/Meow BLE thermal printer is nearby without consuming paper.",
        "inputSchema": object_schema({"printer": printer_property()}),
        "annotations": {
            "title": "Check pocket printer",
            "readOnlyHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "print_note",
        "description": "Physically print a clean wrapped note on a compatible pocket thermal printer. This consumes paper.",
        "inputSchema": object_schema(
            {
                "title": {"type": "string", "description": "Optional short heading.", "maxLength": 120},
                "body": {"type": "string", "description": "Main note text.", "maxLength": 5000},
                "footer": {"type": "string", "description": "Optional small footer.", "maxLength": 300},
                "compact": {"type": "boolean", "default": False},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.32},
                "printer": printer_property(),
            },
            ["body"],
        ),
        "annotations": {"title": "Print note", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "print_checklist",
        "description": "Physically print a checklist with empty and checked boxes. This consumes paper.",
        "inputSchema": object_schema(
            {
                "title": {"type": "string", "maxLength": 120, "default": "Checklist"},
                "items": {"type": "array", "items": {"type": "string", "maxLength": 300}, "minItems": 1, "maxItems": 80},
                "checked": {"type": "array", "items": {"type": "integer", "minimum": 0}, "description": "Zero-based indexes of checked items."},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.32},
                "printer": printer_property(),
            },
            ["items"],
        ),
        "annotations": {"title": "Print checklist", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "print_receipt",
        "description": "Physically print a compact receipt or aligned label/value report. This consumes paper.",
        "inputSchema": object_schema(
            {
                "title": {"type": "string", "maxLength": 120, "default": "Receipt"},
                "lines": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 80,
                    "items": object_schema(
                        {
                            "label": {"type": "string", "maxLength": 160},
                            "value": {"type": "string", "maxLength": 160},
                        },
                        ["label", "value"],
                    ),
                },
                "footer": {"type": "string", "maxLength": 500},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.32},
                "printer": printer_property(),
            },
            ["lines"],
        ),
        "annotations": {"title": "Print receipt", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "print_label",
        "description": "Physically print a boxed label with a title and optional body. This consumes paper.",
        "inputSchema": object_schema(
            {
                "title": {"type": "string", "maxLength": 180},
                "body": {"type": "string", "maxLength": 1500},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.34},
                "printer": printer_property(),
            },
            ["title"],
        ),
        "annotations": {"title": "Print label", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "print_banner",
        "description": "Physically print one large centered headline with an optional subtitle. This consumes paper.",
        "inputSchema": object_schema(
            {
                "text": {"type": "string", "maxLength": 220},
                "subtitle": {"type": "string", "maxLength": 300},
                "boxed": {"type": "boolean", "default": False},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.36},
                "printer": printer_property(),
            },
            ["text"],
        ),
        "annotations": {"title": "Print banner", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "print_image",
        "description": "Physically print an existing local image on a compatible pocket printer with monochrome dithering. This consumes paper.",
        "inputSchema": object_schema(
            {
                "path": {"type": "string", "description": "Absolute path to a local PNG, JPEG, HEIC, GIF, TIFF, or BMP."},
                "caption": {"type": "string", "maxLength": 300},
                "fit": {"type": "string", "enum": ["fit", "fill"], "default": "fit"},
                "dither": {"type": "string", "enum": ["ordered", "threshold"], "default": "ordered"},
                "invert": {"type": "boolean", "default": False},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.3},
                "printer": printer_property(),
            },
            ["path"],
        ),
        "annotations": {"title": "Print image", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "feed_paper",
        "description": "Physically advance blank paper on a compatible pocket printer by a small amount.",
        "inputSchema": object_schema(
            {
                "millimeters": {"type": "number", "minimum": 2, "maximum": 80, "default": 15},
                "printer": printer_property(),
            }
        ),
        "annotations": {"title": "Feed printer paper", "readOnlyHint": False, "idempotentHint": False, "openWorldHint": False},
    },
]


class MCPError(Exception):
    pass


def read_message() -> Optional[Dict[str, Any]]:
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\n", b"\r\n"):
            continue
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1].strip())
            while True:
                header = sys.stdin.buffer.readline()
                if header in (b"\n", b"\r\n", b""):
                    break
            payload = sys.stdin.buffer.read(length)
            return json.loads(payload.decode("utf-8"))
        return json.loads(line.decode("utf-8"))


def send_message(message: Dict[str, Any]) -> None:
    encoded = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(encoded + "\n")
    sys.stdout.flush()


def result_text(text: str, structured=None, is_error=False) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }
    if structured is not None:
        result["structuredContent"] = structured
    return result


def run_driver(driver: str, command: str, job=None, timeout=110, extra_args=None) -> Dict[str, Any]:
    if not os.path.isfile(driver) or not os.access(driver, os.X_OK):
        raise MCPError("Cat printer driver is missing or not executable.")
    payload = None if job is None else json.dumps(job, ensure_ascii=False)
    process = subprocess.run(
        [driver, command] + list(extra_args or []),
        input=payload,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    stdout = process.stdout.strip()
    stderr = process.stderr.strip()
    if process.returncode != 0:
        detail = stderr or stdout or "unknown driver error"
        raise MCPError(detail)
    if not stdout:
        return {"ok": True}
    try:
        return json.loads(stdout.splitlines()[-1])
    except json.JSONDecodeError:
        return {"ok": True, "message": stdout}


def validate_image_path(path: Any) -> str:
    if not isinstance(path, str) or not os.path.isabs(path):
        raise MCPError("print_image requires an absolute local file path.")
    if not os.path.isfile(path):
        raise MCPError("Image file does not exist: " + path)
    return path


def tool_call(driver: str, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "list_printers":
        data = run_driver(driver, "list", timeout=20)
        printers = data.get("printers") or []
        if printers:
            names = ", ".join(item.get("name") or item.get("identifier", "unknown") for item in printers)
            return result_text("Found {} compatible printer candidate(s): {}.".format(len(printers), names), data)
        return result_text("No compatible Cat/Meow BLE printer candidates were found nearby.", data)

    if name == "printer_status":
        selector = args.get("printer")
        extra_args = [selector] if isinstance(selector, str) and selector else []
        data = run_driver(driver, "status", timeout=25, extra_args=extra_args)
        if data.get("found"):
            return result_text(
                "{} is online via Bluetooth (RSSI {}).".format(
                    data.get("name", "Pocket printer"), data.get("rssi", "unknown")
                ), data
            )
        return result_text("Compatible printer was not found. Turn it on and close its phone app.", data, True)

    if name == "feed_paper":
        job = {
            "mode": "feed",
            "millimeters": args.get("millimeters", 15),
            "printer": args.get("printer", ""),
        }
    elif name == "print_note":
        job = {"mode": "note", **args}
    elif name == "print_checklist":
        job = {"mode": "checklist", **args}
    elif name == "print_receipt":
        job = {"mode": "receipt", **args}
    elif name == "print_label":
        job = {"mode": "label", **args}
    elif name == "print_banner":
        job = {"mode": "banner", **args}
    elif name == "print_image":
        job = {"mode": "image", **args}
        job["path"] = validate_image_path(job.get("path"))
    else:
        raise MCPError("Unknown tool: " + name)

    data = run_driver(driver, "print", job)
    mode = job["mode"]
    return result_text("Printed {} on {} successfully.".format(mode, data.get("name", "the pocket printer")), data)


def handle_message(driver: str, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = message.get("method")
    params = message.get("params") or {}
    request_id = message.get("id")

    if request_id is None:
        return None
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Local Cat/Meow BLE thermal-printer tools. Physical print tools consume paper and should be used "
                "only for explicit user requests. Use list_printers when several devices may be nearby, then pass "
                "a Bluetooth name or UUID in the printer field. Choose note, checklist, receipt, label, banner, "
                "or image by intent. Cyrillic is supported."
            ),
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = tool_call(driver, params.get("name", ""), params.get("arguments") or {})
        except (MCPError, subprocess.TimeoutExpired, OSError, ValueError) as exc:
            result = result_text(str(exc), {"ok": False, "error": str(exc)}, True)
    elif method == "resources/list":
        result = {"resources": []}
    elif method == "prompts/list":
        result = {"prompts": []}
    elif method == "shutdown":
        result = None
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": "Method not found: " + str(method)},
        }
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--driver", required=True)
    options = parser.parse_args()

    while True:
        try:
            message = read_message()
            if message is None:
                return 0
            response = handle_message(options.driver, message)
            if response is not None:
                send_message(response)
        except Exception as exc:  # Keep the MCP process alive on malformed input.
            print("cat-printer MCP error: {}".format(exc), file=sys.stderr, flush=True)
            request_id = message.get("id") if isinstance(locals().get("message"), dict) else None
            if request_id is not None:
                send_message({
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32603, "message": str(exc)},
                })


if __name__ == "__main__":
    raise SystemExit(main())
