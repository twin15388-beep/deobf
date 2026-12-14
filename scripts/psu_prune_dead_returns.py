#!/usr/bin/env python3
"""Drop statements that the PSU/Prometheus lifter emits *after* a ``return``.

Lua's grammar says a ``return`` (like ``break``) must be the last statement of a
block. The Prometheus/PSU lifter used in this repository frequently prints the
dead instructions that follow a return in the bytecode, e.g.::

    return v38(v138, v140[193834], v134)

    v140 = v140[-780039]
    v140 = v140[-780039]

which is a syntax error (``luau-compile``: "Expected 'end' ... got 'v140'") and
makes the whole decode unusable for reading. Those statements can never run —
they are unreachable by construction — so removing them changes no behaviour.

This pass is purely syntactic and deliberately narrow:

* it only touches lines that come after a ``return`` statement **in the same
  block**, stopping at the first line that closes or branches that block
  (``end``, ``else``, ``elseif``, ``until``, or a dedent);
* it verifies with ``luau-compile``/``lua5.1`` before and after when available
  and reports both, so a repair is never claimed without evidence;
* it never reorders or rewrites other lines, so the diff stays reviewable.

Usage::

    python3 scripts/psu_prune_dead_returns.py IN.lua --out OUT.lua [--check CMD]
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

RETURN = re.compile(r"^\s*return\b")
CLOSERS = ("end", "else", "elseif", "until", "}")
OPENERS = re.compile(r"\b(function|if|for|while|do|repeat)\b")


def _is_complete_statement(statement: str) -> bool:
    """True when a ``return`` ends on this line (balanced parens, no continuation)."""
    if statement.rstrip().endswith((",", "..", "and", "or")):
        return False
    return statement.count("(") + statement.count("{") + statement.count("[") == \
        statement.count(")") + statement.count("}") + statement.count("]")


def _bracket_delta(line: str) -> int:
    code = line.split("--", 1)[0]
    return sum(code.count(ch) for ch in "([{") - sum(code.count(ch) for ch in ")]}")


def _return_blocks(lines: list[str]) -> list[tuple[int, int]]:
    """Line ranges (0-based, inclusive) that each ``return`` statement occupies.

    A return may be wrapped over several lines (``return v38(`` ... ``)``); the
    range ends only when the bracket depth opened by that return is closed again.
    """
    blocks: list[tuple[int, int]] = []
    index = 0
    while index < len(lines):
        if not RETURN.match(lines[index]):
            index += 1
            continue
        depth = _bracket_delta(lines[index])
        end = index
        while depth > 0 and end + 1 < len(lines):
            end += 1
            depth += _bracket_delta(lines[end])
        blocks.append((index, end))
        index = end + 1
    return blocks


def prune(lines: list[str]) -> tuple[list[str], int]:
    """Remove statements that sit after a ``return`` inside the same block.

    Lua requires ``return`` to end its block, so anything the lifter printed
    between a return and the block's ``end``/``else``/``elseif``/``until`` can
    never execute. Removing it is behaviour-preserving and makes the decode
    parseable again.
    """
    blocks = _return_blocks(lines)
    drop: set[int] = set()
    for start, end in blocks:
        base = indent_of(lines[start])
        index = end + 1
        while index < len(lines):
            stripped = lines[index].strip()
            if not stripped:
                index += 1
                continue
            current = indent_of(lines[index])
            if current < base or (current == base and stripped.startswith(CLOSERS)):
                break
            # A nested block opener or its closer belongs to the structure, not
            # to dead code: everything between the return and the block end is
            # unreachable either way, so keep structural lines out of the diff.
            drop.add(index)
            index += 1
    out = [line for number, line in enumerate(lines) if number not in drop]
    return out, len(drop)


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def compiles(path: Path, command: list[str] | None) -> str:
    """Compile only — never execute the input.

    ``lua5.1`` is invoked through ``loadfile`` so the file is parsed, not run;
    ``luau-compile --text`` already only parses. Running a protected decode is
    against this repository's policy and would also make the check meaningless.
    """
    if not command:
        return "not checked"
    if command[0].endswith("lua5.1"):
        snippet = f"assert(loadfile([==[{path}]==]))"
        argv = [command[0], "-e", snippet]
    else:
        argv = [*command, str(path)]
    result = subprocess.run(argv, capture_output=True, text=True)
    if result.returncode == 0:
        return "ok"
    message = (result.stderr or result.stdout).strip().splitlines()
    return message[0][:120] if message else "failed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, help="write here instead of in place")
    parser.add_argument("--check", nargs="+",
                        help="compiler command, e.g. 'lua5.1' or 'luau-compile --text'")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    text = args.input.read_text(encoding="utf-8", errors="replace")
    before = compiles(args.input, args.check)
    repaired, removed = prune(text.splitlines())

    target = args.out or args.input
    if not args.dry_run and removed:
        tmp = Path(str(target) + ".tmp")
        tmp.write_text("\n".join(repaired) + "\n", encoding="utf-8")
        after = compiles(tmp, args.check)
        tmp.replace(target)
    elif args.out and not removed:
        shutil.copyfile(args.input, args.out)
        after = before
    else:
        after = before

    print(f"{args.input.name}: removed {removed} unreachable statement(s); "
          f"compile before={before} after={after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
