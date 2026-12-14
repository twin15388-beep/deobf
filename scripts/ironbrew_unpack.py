#!/usr/bin/env python3
"""Recover an IronBrew2 / AztupBrew / AmazonBrew payload without running it.

IronBrew2 and its forks (AztupBrew 2.7.x, AmazonBrew in particular) ship the
protected script as a custom base-36 text stream that the generated Lua VM
decodes in two steps: a back-reference LZ77 over 256 single-byte symbols, then
an XOR of every byte with a fixed key written into the VM (here 67). The VM is
plain Lua, so both steps can be replayed statically — nothing from the input is
executed, and the recovered bytes are only parsed, never run.

What this yields:

* ``<out>.bin``     — the recovered byte stream (Lua 5.1 chunk, or the body of
  the chunk with its 12-byte header removed — AmazonBrew strips it);
* ``<out>.strings`` — every length-prefixed string constant in that stream, one
  per line; usually enough to tell a game script from a loader and to read
  remotes, flags and URLs without a decompiler;
* a summary with prototype-ish counts, plus paste-host detection because a body
  that pulls code from a paste site is not publishable in this repository.

Usage::

    python3 scripts/ironbrew_unpack.py INPUT [--out PREFIX] [--limit N]

Reference input: AztupBrew 2.7.2
(``--[[AztupBrew(Fork of IronBrew2): obfuscation; Version 2.7.2]]``).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

VERSION = re.compile(r"Version\s+([\d.]+)")
# The decoder is always called with one long single-quoted base-36 literal.
STREAM = re.compile(r"'([0-9A-Z]{1000,})'")
PASTE_HOSTS = (
    "paste.ee", "pastefy.app", "pastebin.com", "paste.gg", "hastebin.com",
    "rentry.co", "controlc.com", "dpaste.org", "ghostbin.com",
)
# Lua 5.1 constant string: tag 4 is followed by a size_t length in this
# endianness; IronBrew payloads are little-endian with 4-byte integers.
LUA_STRING = re.compile(rb"\x02([\x00-\xff])")


class UnpackError(Exception):
    pass


def find_stream(text: str) -> str:
    best = max((m.group(1) for m in STREAM.finditer(text)), key=len, default="")
    if not best:
        raise UnpackError("no base-36 stream literal found (not IronBrew2/AztupBrew?)")
    return best


def read_field(stream: str, pos: int) -> tuple[int, int]:
    """One base-36 field: a width digit, then that many digits (base-36, 0-9A-Z)."""
    if pos >= len(stream):
        raise UnpackError("stream ends inside a field header")
    width = int(stream[pos], 36)
    pos += 1
    if width == 0:
        return 0, pos
    chunk = stream[pos:pos + width]
    if len(chunk) != width:
        raise UnpackError("stream ends inside a field body")
    return int(chunk, 36), pos + width


def decompress(stream: str) -> bytes:
    """Replay the VM's LZ77: 256 initial symbols, back-references grow the window."""
    window: list[bytes] = [bytes((i,)) for i in range(256)]
    first, pos = read_field(stream, 0)
    previous = bytes((first,))
    out = [previous]
    while pos < len(stream):
        index, pos = read_field(stream, pos)
        chunk = window[index] if index < len(window) else previous + previous[:1]
        window.append(previous + chunk[:1])
        out.append(chunk)
        previous = chunk
    return b"".join(out)


def strip_xor(data: bytes, key: int) -> bytes:
    return bytes(byte ^ key for byte in data)


def guess_key(source: str, packed: bytes) -> int:
    """Find the XOR key the VM applies, without running it.

    The VM XOR-s every payload byte with one constant. Rather than trusting a
    single regex over minified code, every key is tried and scored by how much
    the result looks like Lua: a chunk header, lowercase identifiers such as
    ``GetService``, and printable bytes. Plain upper-case or digit soup (what a
    wrong key produces) scores far lower.
    """
    best_key, best_score = 0, float("-inf")
    for key in range(256):
        sample = strip_xor(packed[:8192], key)
        printable = sum(1 for b in sample if 32 <= b < 127 or b in (9, 10, 13, 0))
        lower = sum(1 for b in sample if 97 <= b < 123)
        score = printable / len(sample) * 3 + lower / len(sample)
        if sample.startswith(b"\x1bLua"):
            score += 10
        score += 0.5 * sample.count(b"GetService") + 0.5 * sample.count(b"game")
        if score > best_score:
            best_key, best_score = key, score
    return best_key


def strings_of(payload: bytes, minimum: int = 2) -> list[str]:
    """Collect length-prefixed Lua 5.1 string constants from a byte stream.

    Works with or without the 12-byte chunk header, so it also handles forks that
    strip the header: every constant is ``0x02`` + little-endian size + bytes.
    """
    found: set[str] = set()
    pos = 0
    while True:
        index = payload.find(b"\x02", pos)
        if index < 0 or index + 5 > len(payload):
            break
        size = int.from_bytes(payload[index + 1:index + 5], "little")
        if minimum <= size <= 4096 and index + 5 + size <= len(payload):
            raw = payload[index + 5:index + 5 + size]
            if raw.endswith(b"\x00"):
                raw = raw[:-1]
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = ""
            if text and all(ch.isprintable() or ch in "\n\t" for ch in text):
                found.add(text)
                pos = index + 5 + size
                continue
        pos = index + 1
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, help="output prefix (default: alongside input)")
    parser.add_argument("--limit", type=int, default=40, help="strings to print (0 = all)")
    args = parser.parse_args(argv)

    text = args.input.read_text(encoding="utf-8", errors="replace")
    try:
        packed = decompress(find_stream(text))
    except UnpackError as error:
        print(f"FAIL {args.input}: {error}", file=sys.stderr)
        return 1

    key = guess_key(text, packed)
    payload = strip_xor(packed, key)
    has_header = payload.startswith(b"\x1bLua")
    strings = strings_of(payload)

    version = VERSION.search(text)
    print(f"input    {args.input}")
    if version:
        print(f"variant  IronBrew2 fork, version {version.group(1)}")
    print(f"stream   {len(packed)} bytes after LZ77, XOR key {key}")
    print(f"payload  {len(payload)} bytes, {'Lua 5.1 chunk header present' if has_header else 'header stripped by the fork'}")
    print(f"strings  {len(strings)} unique")
    paste = [host for host in PASTE_HOSTS if any(host in s for s in strings)]
    if paste:
        print(f"reject   paste host(s) in body: {', '.join(paste)}")

    shown = strings if args.limit == 0 else strings[:args.limit]
    for text_value in shown:
        print(f"  {text_value[:110]}")
    if args.limit and len(strings) > args.limit:
        print(f"  ... {len(strings) - args.limit} more")

    prefix = args.out or args.input
    bin_path = Path(str(prefix) + ".bin")
    strings_path = Path(str(prefix) + ".strings")
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    bin_path.write_bytes(payload)
    strings_path.write_text("\n".join(strings) + "\n", encoding="utf-8")
    print(f"wrote    {bin_path}")
    print(f"wrote    {strings_path}")
    return 0 if not paste else 2


if __name__ == "__main__":
    sys.exit(main())
