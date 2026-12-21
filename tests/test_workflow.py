"""Deterministic smoke tests using synthetic proof text and model fixtures."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import large
from large_tex import Paper


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.source = Path(__file__).resolve().parents[1] / "examples" / "toy.tex"
        self.raw = self.source.read_bytes()
        self.digest = large.digest(self.raw)
        self.lines = self.raw.decode().splitlines()
        self.paper = Paper(self.lines, self.digest)
        self.first = self.lines.index(r"\begin{proof}") + 1
        self.last = self.lines.index(r"\end{proof}") + 1
        self.window = self.paper.plan(10, 1200)[0]
        self.args = SimpleNamespace(
            source=self.source, target_omitted_lines=4, min_lines=None,
            focus="closed form", model=None, review_model=None)
        self.item = dict(
            start=self.first, end=self.last, title="Use the arithmetic-series sum",
            old_route="Induction", new_route="Apply the arithmetic-series formula",
            removed_work="Induction", added_work="Substitution", dependencies="Arithmetic series",
            replacement=r"\begin{proof} The arithmetic series sums to \(n^2\). \end{proof}")

    def test_structure_preserves_external_references(self):
        self.assertTrue(any(w["kind"] == "跨章" for w in self.paper.plan(10, 1200)))
        self.assertLessEqual(self.window["start"], self.first)
        self.assertGreaterEqual(self.window["end"], self.last)
        end = self.last
        start = next(i for i, line in enumerate(self.lines, 1) if r"\label{lem:sum}" in line)
        missing_label = dict(self.item, start=start, end=end, replacement="Replacement.")
        _, problems = self.paper.check_patch(missing_label, self.window)
        self.assertTrue(problems)
        self.assertIn("lem:sum", self.paper.external_calls(start, end))

    def test_review_and_report_with_model_fixtures(self):
        plan_item = dict(start=self.first, end=self.last, title="Arithmetic sum",
                         required_result="Sum formula", work_to_remove="Induction",
                         route="Use arithmetic series", risks="Check the empty sum")
        math = dict(verdict="通过", scope="完整证明阶段不再需要", evidence="Fixture",
                    gap="无", cost="Fixture", added_steps="One substitution",
                    removed_steps=[dict(start=self.first+1, end=self.last-1,
                                        argument="Fixture", resolution="Fixture")])
        integration = dict(verdict="通过", evidence="Fixture", gap="无", cost="Fixture")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(large, "invoke", side_effect=[
                dict(notes="Target found", targets=[plan_item]),
                dict(notes="Candidate found", candidates=[self.item]),
                math, integration,
            ]) as invoke:
                large.process(self.window, self.paper, self.raw, self.args, "mock-codex", root)
            self.assertEqual([call.args[6] for call in invoke.call_args_list],
                             ["high", "max", "max", "max"])
            outcome_file = root / "窗口" / self.window["id"] / "结果.json"
            outcome = json.loads(outcome_file.read_text())
            self.assertEqual(outcome["结果"], "独立复核通过")
            patch_file = root / outcome["补丁"]
            self.assertTrue(patch_file.is_file())
            self.assertIn("+", patch_file.read_text())
            large.write_report(root, {"windows": [self.window], "sha256": self.digest}, self.args)
            self.assertIn("独立复核通过 1 条", (root / "研究汇总.md").read_text())
