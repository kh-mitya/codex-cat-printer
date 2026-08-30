import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cat_protocol import PACKED_WIDTH, build_packets, command, crc8, reverse_bits  # noqa: E402


class ProtocolTests(unittest.TestCase):
    def test_crc_and_envelope_match_known_zero_payload(self):
        self.assertEqual(crc8(b"\x00"), 0)
        self.assertEqual(command(0xA3, b"\x00"), bytes.fromhex("5178a30001000000ff"))

    def test_reverse_bits(self):
        self.assertEqual(reverse_bits(0b00000001), 0b10000000)
        self.assertEqual(reverse_bits(0b10110000), 0b00001101)

    def test_print_transaction_contains_trailing_feed(self):
        packets = build_packets([bytes(PACKED_WIDTH), bytes(PACKED_WIDTH)], density=0.32)
        self.assertEqual(len(packets), 85)
        self.assertTrue(all(packet.startswith(b"\x51\x78") and packet.endswith(b"\xff") for packet in packets))

    def test_feed_transaction_has_no_automatic_trailing_rows(self):
        packets = build_packets([bytes(PACKED_WIDTH)], feed_only=True)
        self.assertEqual(len(packets), 12)

    def test_invalid_row_width_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "48 bytes"):
            build_packets([b"too short"])


if __name__ == "__main__":
    unittest.main()
