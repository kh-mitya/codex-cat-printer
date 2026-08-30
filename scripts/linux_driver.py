#!/usr/bin/env python3
"""Linux renderer and BlueZ/Bleak driver for Cat/Meow thermal printers."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps

from cat_protocol import PACKED_WIDTH, PAPER_WIDTH, build_packets, reverse_bits


AF30_UUID = "0000af30-0000-1000-8000-00805f9b34fb"
AE30_UUID = "0000ae30-0000-1000-8000-00805f9b34fb"
WRITE_UUID = "0000ae01-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000ae02-0000-1000-8000-00805f9b34fb"
KNOWN_PREFIXES = (
    "GB01", "GB02", "GB03", "GT01", "YT01",
    "MX05", "MX06", "MX08", "MX10", "MXTP", "C9", "PD01",
)
PAUSE_PACKET = bytes((0x51, 0x78, 0xAE, 0x01, 0x01, 0x00, 0x10, 0x70, 0xFF))
RESUME_PACKET = bytes((0x51, 0x78, 0xAE, 0x01, 0x01, 0x00, 0x00, 0x00, 0xFF))


def print_json(value: Dict[str, Any]) -> None:
    print(json.dumps(value, ensure_ascii=False, separators=(",", ":")), flush=True)


def read_job() -> Dict[str, Any]:
    payload = sys.stdin.read()
    if not payload.strip():
        raise ValueError("Expected a JSON job on stdin")
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("Print job must be a JSON object")
    return value


def font_candidates(bold: bool = False, mono: bool = False) -> Sequence[str]:
    configured = os.environ.get("CAT_PRINTER_FONT_BOLD" if bold else "CAT_PRINTER_FONT")
    candidates: List[str] = []
    if configured:
        candidates.append(configured)
    if mono:
        candidates.extend((
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
            "/System/Library/Fonts/SFNSMono.ttf",
            "DejaVuSansMono.ttf",
        ))
    elif bold:
        candidates.extend((
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "DejaVuSans-Bold.ttf",
        ))
    else:
        candidates.extend((
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "DejaVuSans.ttf",
        ))
    return candidates


def load_font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    for candidate in font_candidates(bold=bold, mono=mono):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    raise RuntimeError(
        "No Unicode TrueType font was found. Install fonts-dejavu-core or set CAT_PRINTER_FONT."
    )


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> Tuple[int, int]:
    left, top, right, bottom = draw.textbbox((0, 0), text or " ", font=font)
    return max(1, right - left), max(1, bottom - top)


def split_long_word(draw: ImageDraw.ImageDraw, word: str, font: ImageFont.ImageFont, width: int) -> List[str]:
    chunks: List[str] = []
    current = ""
    for character in word:
        candidate = current + character
        if current and text_size(draw, candidate, font)[0] > width:
            chunks.append(current)
            current = character
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks or [""]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> List[str]:
    result: List[str] = []
    for paragraph in str(text).splitlines() or [""]:
        if not paragraph:
            result.append("")
            continue
        line = ""
        for word in paragraph.split():
            pieces = split_long_word(draw, word, font, width)
            for piece in pieces:
                candidate = piece if not line else line + " " + piece
                if line and text_size(draw, candidate, font)[0] > width:
                    result.append(line)
                    line = piece
                else:
                    line = candidate
        result.append(line)
    return result or [""]


def line_height(draw: ImageDraw.ImageDraw, font: ImageFont.ImageFont) -> int:
    return text_size(draw, "Ag", font)[1] + 5


def add_text_block(
    blocks: List[Dict[str, Any]],
    draw: ImageDraw.ImageDraw,
    text: Any,
    font: ImageFont.ImageFont,
    width: int,
    *,
    align: str = "left",
    spacing: int = 8,
) -> None:
    value = str(text or "")
    if not value:
        return
    lines = wrap_text(draw, value, font, width)
    blocks.append({
        "kind": "text",
        "lines": lines,
        "font": font,
        "align": align,
        "height": line_height(draw, font) * len(lines),
        "spacing": spacing,
    })


def render_text_job(job: Dict[str, Any]) -> Image.Image:
    mode = str(job.get("mode", ""))
    compact = bool(job.get("compact", False))
    border = mode == "label" or (mode == "banner" and bool(job.get("boxed", False)))
    margin = 24 if border else 18
    content_width = PAPER_WIDTH - margin * 2
    probe = Image.new("L", (PAPER_WIDTH, 64), 255)
    probe_draw = ImageDraw.Draw(probe)
    blocks: List[Dict[str, Any]] = []

    def rule(spacing: int = 8) -> None:
        blocks.append({"kind": "rule", "height": 7, "spacing": spacing})

    if mode == "note":
        title = str(job.get("title", ""))
        add_text_block(blocks, probe_draw, title, load_font(25 if compact else 30, bold=True), content_width, align="center", spacing=10)
        if title:
            rule(10)
        add_text_block(blocks, probe_draw, job.get("body", ""), load_font(18 if compact else 22), content_width, spacing=12)
        add_text_block(blocks, probe_draw, job.get("footer", ""), load_font(15), content_width, align="center", spacing=0)
    elif mode == "checklist":
        add_text_block(blocks, probe_draw, job.get("title") or "Checklist", load_font(29, bold=True), content_width, align="center", spacing=10)
        rule(8)
        checked = {int(value) for value in job.get("checked", []) if isinstance(value, int)}
        for index, item in enumerate(job.get("items", [])):
            mark = "☑" if index in checked else "☐"
            add_text_block(blocks, probe_draw, "{}  {}".format(mark, item), load_font(22), content_width, spacing=7)
    elif mode == "receipt":
        add_text_block(blocks, probe_draw, job.get("title") or "Receipt", load_font(28, bold=True), content_width, align="center", spacing=9)
        rule(7)
        pair_font = load_font(20, mono=True)
        left_width = int(content_width * 0.62)
        right_width = int(content_width * 0.34)
        for item in job.get("lines", []):
            if not isinstance(item, dict):
                continue
            left_lines = wrap_text(probe_draw, str(item.get("label", "")), pair_font, left_width)
            right_lines = wrap_text(probe_draw, str(item.get("value", "")), pair_font, right_width)
            rows = max(len(left_lines), len(right_lines))
            blocks.append({
                "kind": "pair",
                "left": left_lines,
                "right": right_lines,
                "font": pair_font,
                "height": line_height(probe_draw, pair_font) * rows,
                "spacing": 6,
            })
        rule(8)
        add_text_block(blocks, probe_draw, job.get("footer", ""), load_font(16), content_width, align="center", spacing=0)
    elif mode == "label":
        add_text_block(blocks, probe_draw, job.get("title", ""), load_font(36, bold=True), content_width, align="center", spacing=9)
        add_text_block(blocks, probe_draw, job.get("body", ""), load_font(22), content_width, align="center", spacing=0)
    elif mode == "banner":
        value = str(job.get("text", ""))
        size = 36 if len(value) > 40 else (43 if len(value) > 20 else 52)
        add_text_block(blocks, probe_draw, value, load_font(size, bold=True), content_width, align="center", spacing=10)
        add_text_block(blocks, probe_draw, job.get("subtitle", ""), load_font(23), content_width, align="center", spacing=0)
    else:
        raise ValueError("Unsupported text mode: {}".format(mode))

    total_height = max(80, min(4096, margin * 2 + sum(block["height"] + block["spacing"] for block in blocks)))
    image = Image.new("L", (PAPER_WIDTH, total_height), 255)
    draw = ImageDraw.Draw(image)
    if border:
        draw.rounded_rectangle((7, 7, PAPER_WIDTH - 8, total_height - 8), radius=10, outline=0, width=3)

    cursor = margin
    for block in blocks:
        kind = block["kind"]
        if kind == "text":
            font = block["font"]
            height = line_height(draw, font)
            for line in block["lines"]:
                width, _ = text_size(draw, line, font)
                if block["align"] == "center":
                    x = margin + max(0, (content_width - width) // 2)
                elif block["align"] == "right":
                    x = PAPER_WIDTH - margin - width
                else:
                    x = margin
                draw.text((x, cursor), line, fill=0, font=font)
                cursor += height
        elif kind == "pair":
            font = block["font"]
            height = line_height(draw, font)
            rows = max(len(block["left"]), len(block["right"]))
            for index in range(rows):
                left = block["left"][index] if index < len(block["left"]) else ""
                right = block["right"][index] if index < len(block["right"]) else ""
                draw.text((margin, cursor), left, fill=0, font=font)
                right_width, _ = text_size(draw, right, font)
                draw.text((PAPER_WIDTH - margin - right_width, cursor), right, fill=0, font=font)
                cursor += height
        else:
            y = cursor + 3
            x = margin
            while x < PAPER_WIDTH - margin:
                draw.line((x, y, min(x + 5, PAPER_WIDTH - margin), y), fill=0, width=2)
                x += 9
            cursor += block["height"]
        cursor += block["spacing"]
    return image


def render_image_job(job: Dict[str, Any]) -> Image.Image:
    path = str(job.get("path", ""))
    if not path or not os.path.isfile(path):
        raise ValueError("Unable to read image file: {}".format(path))
    with Image.open(path) as source:
        source = ImageOps.exif_transpose(source).convert("L")
        fill = str(job.get("fit", "fit")) == "fill"
        image_height = PAPER_WIDTH if fill else round(PAPER_WIDTH * source.height / source.width)
        image_height = max(40, min(1800, image_height))
        if fill:
            rendered = ImageOps.fit(source, (PAPER_WIDTH, image_height), method=Image.Resampling.LANCZOS)
        else:
            rendered = source.resize((PAPER_WIDTH, image_height), Image.Resampling.LANCZOS)

    caption = str(job.get("caption", ""))
    caption_height = 52 if caption else 0
    canvas = Image.new("L", (PAPER_WIDTH, image_height + caption_height), 255)
    canvas.paste(rendered, (0, 0))
    if caption:
        draw = ImageDraw.Draw(canvas)
        font = load_font(20)
        lines = wrap_text(draw, caption, font, PAPER_WIDTH - 28)[:2]
        y = image_height + 5
        for line in lines:
            width, _ = text_size(draw, line, font)
            draw.text(((PAPER_WIDTH - width) // 2, y), line, fill=0, font=font)
            y += line_height(draw, font)
    return canvas


def render_job(job: Dict[str, Any]) -> Image.Image:
    mode = str(job.get("mode", ""))
    if mode == "image":
        return render_image_job(job)
    if mode == "feed":
        millimeters = max(2.0, min(80.0, float(job.get("millimeters", 15))))
        return Image.new("L", (PAPER_WIDTH, round(millimeters * 8.0)), 255)
    return render_text_job(job)


def raster_rows(image: Image.Image, job: Dict[str, Any]) -> Iterable[bytes]:
    pixels = image.convert("L").load()
    ordered = str(job.get("dither", "ordered" if job.get("mode") == "image" else "threshold")) == "ordered"
    invert = bool(job.get("invert", False))
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    for y in range(image.height):
        packed = bytearray(PACKED_WIDTH)
        for x in range(PAPER_WIDTH):
            value = int(pixels[x, y])
            if invert:
                value = 255 - value
            threshold = round((bayer[y % 4][x % 4] + 0.5) * 255.0 / 16.0) if ordered else 150
            if value < threshold:
                packed[x // 8] |= 1 << (7 - (x % 8))
        yield bytes(reverse_bits(value) for value in packed)


def is_service(service: str, short: str) -> bool:
    normalized = str(service).lower()
    return normalized == short.lower() or normalized.startswith("0000{}-".format(short.lower()))


def known_name(name: str) -> bool:
    upper = name.upper()
    return any(upper.startswith(prefix) for prefix in KNOWN_PREFIXES)


def matches_selector(name: str, identifier: str, selector: str) -> bool:
    if not selector:
        return True
    lowered = selector.lower()
    return identifier.lower() == lowered or name.lower().startswith(lowered)


async def scan_candidates(timeout: float, selector: str = "", stop_on_match: bool = False):
    try:
        from bleak import BleakScanner
    except ImportError as exc:
        raise RuntimeError("Bleak is not installed. Run ./scripts/setup-linux first.") from exc

    candidates: Dict[str, Tuple[Any, Any, Dict[str, Any]]] = {}
    match_event = asyncio.Event()

    def detected(device, advertisement) -> None:
        name = advertisement.local_name or device.name or "Unknown"
        identifier = device.address
        services = list(advertisement.service_uuids or [])
        advertises_af30 = any(is_service(value, "af30") for value in services)
        advertises_ae30 = any(is_service(value, "ae30") for value in services)
        likely = advertises_af30 or advertises_ae30 or known_name(name)
        selected = matches_selector(name, identifier, selector)
        if not likely and not (selector and selected):
            return
        candidate = {
            "name": name,
            "identifier": identifier,
            "rssi": advertisement.rssi,
            "advertised_services": services,
            "advertises_af30": advertises_af30,
            "advertises_ae30": advertises_ae30,
            "known_model_name": known_name(name),
        }
        candidates[identifier] = (device, advertisement, candidate)
        if selected:
            match_event.set()

    scanner = BleakScanner(detection_callback=detected)
    await scanner.start()
    try:
        if stop_on_match:
            try:
                await asyncio.wait_for(match_event.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                pass
        else:
            await asyncio.sleep(timeout)
    finally:
        await scanner.stop()
    return candidates


async def status_command(selector: str) -> Dict[str, Any]:
    candidates = await scan_candidates(
        float(os.environ.get("CAT_PRINTER_STATUS_SCAN_SECONDS", "12")),
        selector=selector,
        stop_on_match=True,
    )
    for _, _, candidate in candidates.values():
        if matches_selector(candidate["name"], candidate["identifier"], selector):
            return {"ok": True, "found": True, **candidate}
    return {"ok": True, "found": False, "selector": selector}


async def list_command() -> Dict[str, Any]:
    candidates = await scan_candidates(float(os.environ.get("CAT_PRINTER_LIST_SCAN_SECONDS", "8")))
    values = sorted((value[2] for value in candidates.values()), key=lambda item: item["name"].lower())
    return {"ok": True, "count": len(values), "printers": values}


async def print_command(job: Dict[str, Any], packets: Sequence[bytes]) -> Dict[str, Any]:
    try:
        from bleak import BleakClient
    except ImportError as exc:
        raise RuntimeError("Bleak is not installed. Run ./scripts/setup-linux first.") from exc

    selector = str(job.get("printer") or os.environ.get("CAT_PRINTER_SELECTOR", ""))
    candidates = await scan_candidates(
        float(os.environ.get("CAT_PRINTER_PRINT_SCAN_SECONDS", "20")),
        selector=selector,
        stop_on_match=True,
    )
    selected = None
    for value in candidates.values():
        if matches_selector(value[2]["name"], value[2]["identifier"], selector):
            selected = value
            break
    if selected is None:
        raise RuntimeError("Compatible printer was not found. Turn it on and close its phone app.")

    device, _advertisement, candidate = selected
    paused = False

    def notification(_sender, data: bytearray) -> None:
        nonlocal paused
        value = bytes(data)
        if value == PAUSE_PACKET:
            paused = True
        elif value == RESUME_PACKET:
            paused = False

    packet_delay = max(0.005, float(os.environ.get("CAT_PRINTER_PACKET_DELAY_MS", "22")) / 1000.0)
    async with BleakClient(device, timeout=30.0) as client:
        write_characteristic = client.services.get_characteristic(WRITE_UUID)
        if write_characteristic is None:
            raise RuntimeError("Connected device does not expose Cat/Meow characteristic AE01.")
        notify_characteristic = client.services.get_characteristic(NOTIFY_UUID)
        if notify_characteristic is not None:
            await client.start_notify(notify_characteristic, notification)

        max_write = max(20, int(write_characteristic.max_write_without_response_size or 20))
        for packet in packets:
            while paused:
                await asyncio.sleep(0.08)
            for offset in range(0, len(packet), max_write):
                await client.write_gatt_char(
                    write_characteristic,
                    packet[offset:offset + max_write],
                    response=False,
                )
                if len(packet) > max_write:
                    await asyncio.sleep(0.008)
            await asyncio.sleep(packet_delay)
        await asyncio.sleep(1.5)

    return {
        "ok": True,
        "printed": True,
        "name": candidate["name"],
        "identifier": candidate["identifier"],
        "rssi": candidate["rssi"],
        "packets": len(packets),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="cat-printer-linux-driver")
    parser.add_argument("command", choices=("list", "status", "print", "render"))
    parser.add_argument("argument", nargs="?")
    options = parser.parse_args(argv)

    try:
        if options.command == "list":
            print_json(asyncio.run(list_command()))
            return 0
        if options.command == "status":
            selector = options.argument or os.environ.get("CAT_PRINTER_SELECTOR", "")
            print_json(asyncio.run(status_command(selector)))
            return 0

        job = read_job()
        image = render_job(job)
        if options.command == "render":
            if not options.argument:
                raise ValueError("render requires an output PNG path")
            output = Path(options.argument)
            output.parent.mkdir(parents=True, exist_ok=True)
            image.save(str(output), format="PNG")
            print_json({
                "ok": True,
                "rendered": True,
                "path": str(output),
                "width": image.width,
                "height": image.height,
            })
            return 0

        rows = raster_rows(image, job)
        packets = build_packets(
            rows,
            density=float(job.get("density", 0.32)),
            feed_only=str(job.get("mode", "")) == "feed",
        )
        print_json(asyncio.run(print_command(job, packets)))
        return 0
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
