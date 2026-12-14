#!/usr/bin/env python3
"""Measure how much of a recovered script is real logic and how much is UI shell.

The failure mode this guards against is the one that makes a deobfuscation pass
look successful while it is not: the UI layer (window, tabs, toggles, labels)
survives because it is plain Lua around the protected payload, while the
protected handler bodies stay behind as empty callbacks, `_G.X = flag`
assignments, `error("devirt: ...")` markers or unlifted VM stubs.  A file can
therefore be 300 lines of clean Fluent/KaVo menu code and contain **zero**
recovered game logic.

Given a recovered file (and, for reference, the recovered payload of the same
input), this prints a small, factual report:

* how many UI statements and how many functional statements are present;
* how many callbacks are hollow (declared but with no effect beyond a global
  flag or a `print`), which is the strongest "functionality was dropped" signal;
* whether scaffolding markers (unlifted VM stubs, `devirt:` errors) are present;
* a verdict that never claims more than the markers support.

Nothing is executed: this is a static reader of the produced file.

    python3 scripts/check_recovery_completeness.py out/luau/*.lua
    python3 scripts/check_recovery_completeness.py payload.lua --json rows.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

UI_CALL = re.compile(
    r"\b(?:CreateWindow|CreateLib|AddTab|CreateTab|AddToggle|CreateToggle|AddSlider|CreateSlider|"
    r"AddDropdown|CreateDropdown|AddButton|CreateButton|AddParagraph|AddLabel|CreateLabel|"
    r"AddSection|CreateSection|AddColorPicker|CreateColorPicker|AddTextbox|CreateTextbox|"
    r"Notify|SetClipboard|AddKeybind|\bTab:|\bWindow:|\bSection:)")

FUNCTIONAL = re.compile(
    r"(?:FireServer|InvokeServer|:Fire\s*\(|:Invoke\s*\(|GetService\s*\(\s*[\"']\w|"
    r"WaitForChild\s*\(\s*[\"']\w|HumanoidRootPart|CFrame|TweenService|RunService\.\w+:Connect|"
    r"ReplicatedStorage|TeleportService|MouseButton1|IsKeyDown|GetMouse|Raycast|"
    r"FindFirstChild\s*\(\s*[\"'](?:Remote|Event|Net|RE/|RF/))")

SCAFFOLD = (
    ("luraph_runtime_stub", re.compile(r"luraph_runtime\d+")),
    ("devirt_error", re.compile(r'error\(\s*"devirt:')),
    ("not_devirtualized", re.compile(r"Luraph runtime function, not devirtualized")),
    ("lph_marker", re.compile(r"LPH_(?:ENCFUNC|ENCSTR|CRASH|NO_VIRTUALIZE)")),
    ("unlifted_block", re.compile(r"unlifted block")),
)

HANDLER = re.compile(r":OnChanged\(\s*function\(([^)]*)\)(.*?)\n\s*end\s*\)", re.S)

GLOBAL_FLAG = re.compile(r"^\s*_G\.\w+\s*=\s*\w+\s*$")
NOISE_ONLY = re.compile(r"^\s*(?:print\(.*\)|--.*)?$")


def _statements(body: str) -> list[str]:
    return [line for line in body.splitlines() if line.strip()]


def classify(text: str) -> dict:
    lines = text.splitlines()
    ui_hits = len(UI_CALL.findall(text))
    functional_hits = len(FUNCTIONAL.findall(text))

    handlers = HANDLER.findall(text)
    hollow = 0
    hollow_details = []
    for params, body in handlers:
        statements = _statements(body)
        effective = [s for s in statements
                     if not GLOBAL_FLAG.match(s) and not NOISE_ONLY.match(s)
                     and not s.strip().startswith("end")]
        if not effective:
            hollow += 1
            hollow_details.append(" ".join(s.strip() for s in statements)[:110])

    scaffolding = []
    scaffold_hits = 0
    for name, pattern in SCAFFOLD:
        hits = len(pattern.findall(text))
        if hits:
            scaffolding.append(name)
            scaffold_hits += hits

    # A file with UI but no functional statements and hollow callbacks is a
    # menu shell: exactly the "kept the UI, dropped the functionality" case.
    # Stub-laden output (an unlifted VM dump) is scaffolding even when a few
    # incidental calls such as GetService("") are still visible in it.
    if scaffold_hits >= 20 and functional_hits < 20:
        verdict = "scaffolding_only"
    elif scaffolding and functional_hits == 0:
        verdict = "scaffolding_only"
    elif functional_hits == 0 and ui_hits > 0:
        verdict = "ui_only"
    elif ui_hits > 0 and hollow and len(hollow_details) >= max(1, len(handlers) // 2):
        verdict = "ui_with_hollow_handlers"
    elif functional_hits > 0:
        verdict = "functional_present"
    else:
        verdict = "unclassified"

    return {
        "lines": len(lines),
        "bytes": len(text.encode("utf-8")),
        "ui_statements": ui_hits,
        "functional_statements": functional_hits,
        "handlers": len(handlers),
        "hollow_handlers": hollow,
        "hollow_examples": hollow_details[:3],
        "scaffolding": scaffolding,
        "scaffolding_hits": scaffold_hits,
        "verdict": verdict,
    }


def report(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    row = {"path": str(path)}
    row.update(classify(text))
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path, help="recovered files to inspect")
    parser.add_argument("--json", type=Path, help="write the rows as JSON")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 when any file is not verdict=functional_present")
    args = parser.parse_args(argv)

    rows = []
    for path in args.paths:
        if not path.is_file():
            parser.error(f"no such file: {path}")
        rows.append(report(path))

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

    header = f"{'verdict':<26} {'lines':>7} {'ui':>5} {'func':>5} {'handlers':>8} {'hollow':>6}  file"
    print(header)
    for row in rows:
        print(f"{row['verdict']:<26} {row['lines']:>7} {row['ui_statements']:>5} "
              f"{row['functional_statements']:>5} {row['handlers']:>8} {row['hollow_handlers']:>6}  {row['path']}")

    bad = [row for row in rows if row["verdict"] != "functional_present"]
    print(f"# {len(rows)} file(s); {len(bad)} without proven functionality", file=sys.stderr)
    return 1 if args.strict and bad else 0


if __name__ == "__main__":
    sys.exit(main())
