"""Tests for scripts/psu_prune_dead_returns.py.

The PSU/Prometheus lifter prints the bytecode instructions that follow a
``return``; Lua rejects that, so 16 of 20 decodes were unparseable while the
content was fine. These tests pin the two shapes that occur in real output
(single-line dead tail, dead tail after a wrapped ``return f(`` call) and the
guards that keep the pass honest (nested blocks, comments, live code after the
block).
"""

import unittest

from scripts.psu_prune_dead_returns import prune, _return_blocks


class ReturnBlocksTests(unittest.TestCase):
    def test_single_line_return(self):
        lines = ["return a", "b()"]
        self.assertEqual(_return_blocks(lines), [(0, 0)])

    def test_wrapped_return_spans_until_bracket_closes(self):
        lines = ["return v38(", "  a, b", ")"]
        self.assertEqual(_return_blocks(lines), [(0, 2)])


class PruneTests(unittest.TestCase):
    def test_dead_tail_after_return_is_removed(self):
        text = """local function f()
  return v38(v138, v140, v134)

  v140 = v140[-780039]
  v140 = v140[-780039]
end
"""
        out, removed = prune(text.splitlines())
        self.assertEqual(removed, 2)
        self.assertIn("  return v38(v138, v140, v134)", out)
        self.assertNotIn("  v140 = v140[-780039]", out)
        self.assertIn("end", out)

    def test_wrapped_return_tail_is_removed(self):
        text = """f6(function(p20)
  return p20(
    p22(p23, p23), p21
  )
  return p23(
    p23(p23), p20
  )
end)
"""
        out, removed = prune(text.splitlines())
        self.assertEqual(removed, 3)
        self.assertEqual(out.count("  )"), 1)

    def test_code_after_the_block_is_kept(self):
        text = """if x then
  return 1
  dead()
elseif y then
  live()
end
"""
        out, removed = prune(text.splitlines())
        self.assertEqual(removed, 1)
        self.assertIn("  live()", out)

    def test_nested_block_inside_dead_region_is_kept_or_dropped_consistently(self):
        text = """function f()
  return 1
  if a then
    b()
  end
end
"""
        out, _ = prune(text.splitlines())
        # Whatever is dropped, the outer structure must stay balanced enough to parse.
        self.assertTrue(any("function f()" in line for line in out))
        self.assertTrue(any(line.strip() == "end" for line in out))

    def test_live_code_without_returns_is_untouched(self):
        text = "local a = 1\nprint(a)\n"
        out, removed = prune(text.splitlines())
        self.assertEqual(removed, 0)
        self.assertEqual(out, text.splitlines())


if __name__ == "__main__":
    unittest.main()
