"""Tests for scripts/check_recovery_completeness.py.

The point of the tool is to catch the "kept the UI, dropped the functionality"
outcome, so the fixtures below are the three shapes that matter: a hollow menu
shell, an unlifted VM dump with runtime stubs, and a body whose handlers really
do call remotes.
"""

import unittest

from scripts.check_recovery_completeness import classify

HOLLOW_SHELL = """
local Window = Library:CreateWindow({ Title = "Hub" })
local Tab = Window:AddTab("Main")
local Toggle = Tab:AddToggle("AutoSpike", { Title = "Auto Spike" })
Toggle:OnChanged(function(arg, arg2)
    _G.AutoSpike = arg
    print("Spike", arg)
end)
local Toggle2 = Tab:AddToggle("BallTrajectory", { Title = "Trajectory" })
Toggle2:OnChanged(function(arg7, arg8)
    _G.BallTrajectory = arg7
    local Part = Instance.new("Part")
    Part.Name = "ArcSegment_1"
end)
Window:SelectTab(1)
"""

VM_DUMP = "\n".join(
    ["local function luraph_runtime1(...)", '\terror("Luraph runtime function, not devirtualized")', "end"]
    + [f"luraph_runtime1({i})" for i in range(40)]
) + '\nerror("devirt: numeric for with symbolic bounds (at 0:4608)")\n'

FUNCTIONAL = """
local remote = game:GetService("ReplicatedStorage"):WaitForChild("Buy")
local button = Tab:AddButton("Buy", function()
    remote:FireServer("1x Lucky Arrow", 50000)
end)
RunService.Heartbeat:Connect(function()
    if Players.LocalPlayer.Character.Humanoid.Health > 0 then
        remote:FireServer("Sell")
    end
end)
"""


class CompletenessTests(unittest.TestCase):
    def test_hollow_menu_shell_is_flagged(self):
        # No functional statement at all: this is a menu shell, and it must not
        # be reported as a recovery just because the window builds cleanly.
        row = classify(HOLLOW_SHELL)
        self.assertEqual(row["verdict"], "ui_only")
        self.assertGreaterEqual(row["hollow_handlers"], 1)
        # The surviving statements are flag assignments and a print, nothing else.
        self.assertEqual(row["functional_statements"], 0)

    def test_vm_dump_with_stubs_is_scaffolding_even_with_incidental_calls(self):
        row = classify(VM_DUMP + '\nlocal x = game:GetService("Workspace")\n')
        self.assertEqual(row["verdict"], "scaffolding_only")
        self.assertIn("luraph_runtime_stub", row["scaffolding"])
        self.assertIn("devirt_error", row["scaffolding"])

    def test_flag_only_handler_among_real_ones_is_counted_hollow(self):
        # The real failure mode: one handler survived, the rest only set a flag.
        mixed = FUNCTIONAL + """
local T2 = Tab:AddToggle("AutoSpike", { Title = "Auto Spike" })
T2:OnChanged(function(arg, arg2)
    _G.AutoSpike = arg
end)
local T3 = Tab:AddToggle("ToBallSpot", { Title = "To Ball Spot" })
T3:OnChanged(function(arg5, arg6)
    _G.Ball = arg5
    print("Ball", arg5)
end)
"""
        row = classify(mixed)
        self.assertEqual(row["verdict"], "ui_with_hollow_handlers")
        self.assertEqual(row["hollow_handlers"], 2)
        self.assertEqual(len(row["hollow_examples"]), 2)

    def test_real_remote_calls_count_as_functionality(self):
        row = classify(FUNCTIONAL)
        self.assertEqual(row["verdict"], "functional_present")
        self.assertGreaterEqual(row["functional_statements"], 2)
        self.assertEqual(row["hollow_handlers"], 0)

    def test_line_and_byte_counts_are_reported(self):
        row = classify(FUNCTIONAL)
        self.assertEqual(row["lines"], len(FUNCTIONAL.splitlines()))
        self.assertEqual(row["bytes"], len(FUNCTIONAL.encode("utf-8")))


if __name__ == "__main__":
    unittest.main()
