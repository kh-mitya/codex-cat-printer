#!/usr/bin/env python3
"""Pure-Python Cat/Meow 0x5178 packet encoder.

This module has no Bluetooth or rendering dependencies so its packet format can
be tested on every platform. Raster rows are expected to be exactly 384 pixels
(48 bytes) wide and already bit-reversed for the printer.
"""

from __future__ import annotations

from typing import Iterable, List


PAPER_WIDTH = 384
PACKED_WIDTH = PAPER_WIDTH // 8


def crc8(data: bytes) -> int:
    """Return the CRC-8/ATM checksum used by Cat/Meow packets."""

    crc = 0
    for value in data:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def command(command_id: int, payload: bytes = b"") -> bytes:
    """Wrap one payload in the proprietary 0x51 0x78 command envelope."""

    if not 0 <= command_id <= 0xFF:
        raise ValueError("command_id must fit in one byte")
    if len(payload) > 0xFF:
        raise ValueError("payload cannot exceed 255 bytes")
    return bytes((0x51, 0x78, command_id, 0x00, len(payload), 0x00)) + payload + bytes((crc8(payload), 0xFF))


def reverse_bits(value: int) -> int:
    """Reverse the bit order in one byte."""

    value = ((value & 0xAA) >> 1) | ((value & 0x55) << 1)
    value = ((value & 0xCC) >> 2) | ((value & 0x33) << 2)
    return ((value & 0xF0) >> 4) | ((value & 0x0F) << 4)


def build_packets(rows: Iterable[bytes], *, density: float = 0.32, feed_only: bool = False) -> List[bytes]:
    """Build a complete print transaction from packed raster rows."""

    density = max(0.15, min(0.9, float(density)))
    energy_value = round(density * 65535.0)
    energy = bytes((energy_value & 0xFF, energy_value >> 8))
    lattice_start = bytes((0xAA, 0x55, 0x17, 0x38, 0x44, 0x5F, 0x5F, 0x5F, 0x44, 0x38, 0x2C))
    lattice_end = bytes((0xAA, 0x55, 0x17, 0, 0, 0, 0, 0, 0, 0, 0x17))

    packets = [
        command(0xA3, b"\x00"),
        command(0xA3, b"\x00"),
        command(0xA4, bytes((50,))),
        command(0xBD, bytes((32,))),
        command(0xAF, energy),
        command(0xBE, b"\x01"),
        command(0xA9, b"\x00"),
        command(0xA6, lattice_start),
    ]

    for row in rows:
        if len(row) != PACKED_WIDTH:
            raise ValueError("each raster row must be exactly 48 bytes")
        packets.append(command(0xA2, row))

    packets.extend((command(0xA6, lattice_end), command(0xBD, bytes((8,)))))
    if not feed_only:
        blank = bytes(PACKED_WIDTH)
        packets.extend(command(0xA2, blank) for _ in range(72))
    packets.append(command(0xA3, b"\x00"))
    return packets
