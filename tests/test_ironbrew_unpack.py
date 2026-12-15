"""Tests for scripts/ironbrew_unpack.py.

The decoder is replayed from the VM's own logic (base-36 field reader, then
back-reference LZ77, then XOR with the VM's key), so the fixtures check the two
steps independently and then the end-to-end string pool.
"""

import unittest

from scripts.ironbrew_unpack import (
    UnpackError,
    decompress,
    find_stream,
    guess_key,
    read_field,
    strings_of,
    strip_xor,
)

# Hand-built stream, base-36: a width digit then that many value digits.
# "1G" = one digit G (16), "1H" = 17, "1I" = 18.
LITERAL_STREAM = "1G1H1I"


class FieldReaderTests(unittest.TestCase):
    def test_width_digit_then_digits(self):
        # width "1", value "G" -> 16; width "2", value "A5" -> 365
        self.assertEqual(read_field("1G", 0), (16, 2))
        self.assertEqual(read_field("2A5", 0), (365, 3))

    def test_zero_width_means_zero(self):
        self.assertEqual(read_field("065", 0), (0, 1))

    def test_truncated_body_raises(self):
        with self.assertRaises(UnpackError):
            read_field("A65", 0)  # width 10, only 2 digits follow


class DecompressTests(unittest.TestCase):
    def test_literals_are_read_in_order(self):
        self.assertEqual(decompress(LITERAL_STREAM), b"\x10\x11\x12")

    def test_back_reference_copies_window_entry(self):
        # The window starts as the 256 single-byte symbols, so index 16 is b"\x10".
        self.assertEqual(decompress("1G" + "1" + "0"), b"\x10\x00")


class KeyTests(unittest.TestCase):
    def test_key_recovered_from_plausible_text(self):
        payload = strip_xor(b'game:GetService("Players")', 42)
        self.assertEqual(guess_key("", payload), 42)

    def test_lua_header_wins(self):
        payload = strip_xor(b"\x1bLua" + bytes(range(60)), 7)
        self.assertEqual(guess_key("", payload), 7)


class StringPoolTests(unittest.TestCase):
    def test_length_prefixed_constants_are_extracted(self):
        body = b"\x02\x04\x00\x00\x00game\x00\x02\x0a\x00\x00\x00GetService\x00"
        self.assertEqual(strings_of(body), sorted(["game", "GetService"]))

    def test_binary_noise_is_ignored(self):
        self.assertEqual(strings_of(b"\x02\xff\x00\x00\x00xx"), [])


class StreamFinderTests(unittest.TestCase):
    def test_long_literal_is_chosen(self):
        text = "f('" + "2A" * 800 + "') and f('short')"
        self.assertEqual(len(find_stream(text)), 1600)

    def test_missing_stream_raises(self):
        with self.assertRaises(UnpackError):
            find_stream("local x = 1")


if __name__ == "__main__":
    unittest.main()
