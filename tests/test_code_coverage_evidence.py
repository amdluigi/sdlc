import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "skills" / "sdlc" / "scripts" / "validate_artifacts.py"


class CodeCoverageEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        (self.project / "source.js").write_text("one\ntwo\n", encoding="utf-8")
        (self.project / ".gitignore").write_text(
            "evidence.json\ncoverage.info\ncoverage/\n", encoding="utf-8"
        )
        self.git("add", "source.js", ".gitignore")
        self.git("commit", "-qm", "fixture")
        self.revision = self.git("rev-parse", "HEAD").strip()
        self.descriptor = {
            "schemaVersion": 1,
            "report": "coverage.info",
            "tool": "Node.js",
            "revision": self.revision,
            "sources": ["source.js"],
            "exclusions": [],
            "policy": {"source": "project policy", "minimumLinePercent": 50},
        }
        self.report = "SF:source.js\nDA:1,1\nDA:2,0\nLF:2\nLH:1\nend_of_record\n"

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.project), *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def assess(self):
        report_path = self.project / "coverage.info"
        if self.report is None:
            report_path.unlink(missing_ok=True)
        else:
            report_path.write_text(self.report, encoding="utf-8")
        descriptor_text = getattr(self, "descriptor_text", None) or json.dumps(self.descriptor)
        (self.project / "evidence.json").write_text(descriptor_text, encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable, str(HELPER), "assess-code-coverage",
                "--project-root", str(self.project),
                "--descriptor", "evidence.json",
            ],
            capture_output=True, text=True,
        )
        self.assertTrue(result.stdout, result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_explicit_report_and_inclusive_threshold(self):
        code, result = self.assess()
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "meets-policy")
        self.assertEqual(result["metric"], "line")
        self.assertEqual(result["linesFound"], 2)
        self.assertEqual(result["linesHit"], 1)
        self.assertEqual(result["percentage"], 50)
        self.assertEqual(result["provenance"], "operator-declared")
        self.assertIn("does not independently prove", result["limitations"])
        self.assertEqual(result["descriptor"], "evidence.json")
        self.assertEqual(result["revision"], self.revision)
        self.assertEqual(result["sources"], ["source.js"])
        self.assertEqual(result["policy"],
                         {"source": "project policy", "minimumLinePercent": "50"})

    def test_thresholds_below_at_and_above(self):
        for threshold, expected in ((49, "meets-policy"), (50, "meets-policy"),
                                    (51, "below-policy")):
            with self.subTest(threshold=threshold):
                self.descriptor["policy"]["minimumLinePercent"] = threshold
                code, result = self.assess()
                self.assertEqual((code, result["status"]), (0, expected))
        self.report = "SF:source.js\nDA:1,1\nDA:2,1\nLF:2\nLH:2\nend_of_record\n"
        self.descriptor["policy"]["minimumLinePercent"] = 70
        self.assertEqual(self.assess()[1]["status"], "meets-policy")

    def test_missing_policy_is_unavailable(self):
        self.descriptor["policy"] = None
        code, result = self.assess()
        self.assertNotEqual(code, 0)
        self.assertEqual((result["status"], result["reason"]),
                         ("unavailable", "policy-missing"))

    def test_unsupported_tool_cannot_meet_policy(self):
        self.descriptor["tool"] = "Unsupported coverage tool"
        code, result = self.assess()
        self.assertNotEqual(code, 0)
        self.assertEqual((result["status"], result["reason"]),
                         ("unavailable", "tool-unsupported"))

    def test_documented_node_tool_declaration_is_supported(self):
        self.descriptor["tool"] = "Node.js built-in test coverage"
        code, result = self.assess()
        self.assertEqual((code, result["status"]), (0, "meets-policy"))

    def test_missing_report_has_a_distinct_reason(self):
        self.report = None
        code, result = self.assess()
        self.assertNotEqual(code, 0)
        self.assertEqual(result["reason"], "report-unavailable")

    def test_threshold_comparison_does_not_round_up(self):
        self.report = "SF:source.js\nDA:1,1\nDA:2,0\nDA:3,0\nLF:3\nLH:1\nend_of_record\n"
        self.descriptor["policy"]["minimumLinePercent"] = 33.333333333333336
        self.assertEqual(self.assess()[1]["status"], "below-policy")

    def test_exact_decimal_threshold_is_preserved(self):
        self.descriptor["policy"]["minimumLinePercent"] = "NUMBER"
        self.descriptor_text = json.dumps(self.descriptor).replace(
            '"NUMBER"', "50.0000000000000001"
        )
        code, result = self.assess()
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "below-policy")
        self.assertEqual(result["policy"]["minimumLinePercent"], "50.0000000000000001")

    def test_extreme_zero_exponent_is_rejected(self):
        self.descriptor["policy"]["minimumLinePercent"] = "NUMBER"
        for value in ("0e1000", "0e9999999999999999999"):
            with self.subTest(value=value):
                self.descriptor_text = json.dumps(self.descriptor).replace('"NUMBER"', value)
                code, result = self.assess()
                self.assertNotEqual(code, 0)
                self.assertEqual(result["reason"], "descriptor-invalid")

    def test_stale_and_dirty_revision_are_unavailable(self):
        self.descriptor["revision"] = "0" * len(self.revision)
        self.assertEqual(self.assess()[1]["reason"], "revision-mismatch")
        self.descriptor["revision"] = self.revision
        (self.project / "source.js").write_text("changed\n", encoding="utf-8")
        self.assertEqual(self.assess()[1]["reason"], "working-tree-dirty")

    def test_ignored_source_cannot_claim_current_git_revision(self):
        (self.project / ".git" / "info" / "exclude").write_text(
            "ignored.js\n", encoding="utf-8"
        )
        (self.project / "ignored.js").write_text("ignored\n", encoding="utf-8")
        self.descriptor["sources"] = ["ignored.js"]
        self.report = "SF:ignored.js\nDA:1,1\nLF:1\nLH:1\nend_of_record\n"
        self.assertEqual(self.assess()[1]["reason"], "source-not-tracked")

    def test_scope_and_empty_report_are_not_a_pass(self):
        (self.project / "other.js").write_text("other\n", encoding="utf-8")
        self.git("add", "other.js")
        self.git("commit", "-qm", "another source")
        self.descriptor["revision"] = self.git("rev-parse", "HEAD").strip()
        self.descriptor["sources"].append("other.js")
        self.assertEqual(self.assess()[1]["reason"], "scope-incomplete")
        self.descriptor["sources"].pop()
        self.report = ""
        self.assertEqual(self.assess()[1]["reason"], "report-empty")
        self.report = "SF:source.js\nLF:0\nLH:0\nend_of_record\n"
        self.assertEqual(self.assess()[1]["reason"], "zero-denominator")

    def test_malformed_report_is_unavailable(self):
        for report in (
            "SF:source.js\nDA:1,1\nLF:2\nLH:1\nend_of_record\n",
            "SF:source.js\nDA:1,1\nDA:1,0\nLF:2\nLH:1\nend_of_record\n",
            "SF:source.js\nDA:1,1\nLF:1\nLH:2\nend_of_record\n",
            "SF:source.js\nDA:1," + "9" * 5000 + "\nLF:1\nLH:1\nend_of_record\n",
        ):
            with self.subTest(report=report):
                self.report = report
                code, result = self.assess()
                self.assertNotEqual(code, 0)
                self.assertEqual(result["reason"], "report-malformed")

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_real_node_lcov_report(self):
        (self.project / "source.js").write_text(
            "module.exports = () => 42;\n", encoding="utf-8"
        )
        (self.project / "source.test.js").write_text(
            "const test = require('node:test');\n"
            "const assert = require('node:assert/strict');\n"
            "test('value', () => assert.equal(require('./source')(), 42));\n",
            encoding="utf-8",
        )
        self.git("add", "source.js", "source.test.js")
        self.git("commit", "-qm", "node fixture")
        self.descriptor["revision"] = self.git("rev-parse", "HEAD").strip()
        (self.project / "coverage").mkdir()
        self.descriptor["report"] = "coverage/lcov.info"
        run = subprocess.run(
            ["node", "--test", "--experimental-test-coverage",
             "--test-coverage-include=**/source.js", "--test-reporter=lcov",
             "--test-reporter-destination=coverage/lcov.info",
             "source.test.js"],
            cwd=self.project, capture_output=True, text=True, check=True,
        )
        self.assertEqual(run.stdout, "")
        self.report = (self.project / "coverage" / "lcov.info").read_text(encoding="utf-8")
        code, result = self.assess()
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "meets-policy")
        self.assertGreater(result["linesFound"], 0)

    def test_path_escape_and_invalid_policy_are_unavailable(self):
        self.descriptor["report"] = "../outside.info"
        self.assertEqual(self.assess()[1]["reason"], "path-invalid")
        if sys.platform == "win32":
            self.descriptor["report"] = "..\\outside.info"
            self.assertEqual(self.assess()[1]["reason"], "path-invalid")
        self.descriptor["report"] = "coverage.info"
        self.descriptor["policy"]["minimumLinePercent"] = True
        self.assertEqual(self.assess()[1]["reason"], "descriptor-invalid")
        self.descriptor["policy"]["minimumLinePercent"] = 10 ** 400
        self.assertEqual(self.assess()[1]["reason"], "descriptor-invalid")


if __name__ == "__main__":
    unittest.main()
