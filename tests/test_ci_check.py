"""ci_check decides CI on the exact head; only the gh transport is a stand-in."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill" / "scripts" / "ci_check.py"
HEAD = "a" * 40


def check_run(name, status="completed", conclusion="success"):
    return {"name": name, "status": status, "conclusion": conclusion, "head_sha": HEAD}


def workflow_run(name, status="completed", conclusion="success"):
    return {"id": 1, "name": name, "status": status, "conclusion": conclusion, "head_sha": HEAD}


def pr(rollup, state="OPEN", head=HEAD):
    return {"state": state, "headRefOid": head, "baseRefName": "main", "statusCheckRollup": rollup}


GREEN_ROLLUP = [{"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}]


class CICheckTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(f"#!/bin/sh\nexec {sys.executable!s} {ROOT / 'tests' / 'fake_gh.py'!s} \"$@\"\n")
        gh.chmod(0o755)
        self.env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])
        self.env.pop("GH_TOKEN", None)
        self.env.pop("GITHUB_TOKEN", None)

    def run_check(self, scenario, *extra):
        path = self.tmp / "scenario.json"
        path.write_text(json.dumps(scenario))
        env = dict(self.env, FAKE_GH_SCENARIO=str(path))
        proc = subprocess.run([sys.executable, str(SCRIPT), "--repo", "owner/repo", "--pr", "7", "--head", HEAD,
                               *extra], capture_output=True, text=True, env=env, timeout=30)
        return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else None, proc

    def test_completed_failed_workflow_fails_even_when_the_rollup_is_green(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")],
                                          "workflow_runs": [workflow_run("test"),
                                                            workflow_run("lint", conclusion="startup_failure")]})
        self.assertEqual((code, result["status"]), (1, "failed"))
        self.assertTrue(any("lint" in reason for reason in result["reasons"]))

    def test_failed_check_run_on_the_head_fails(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP),
                                          "check_runs": [check_run("test", conclusion="failure")]})
        self.assertEqual((code, result["status"]), (1, "failed"))

    def test_unfinished_workflow_is_pending(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")],
                                          "workflow_runs": [workflow_run("test", status="in_progress",
                                                                         conclusion=None)]})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_no_checks_at_all_is_pending_not_success(self):
        code, result, _ = self.run_check({"pr": pr([])})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_only_skipped_checks_are_pending(self):
        skipped = [{"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": "SKIPPED"}]
        code, result, _ = self.run_check({"pr": pr(skipped), "check_runs": [check_run("test", conclusion="skipped")]})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_skipped_beside_success_is_success(self):
        rollup = GREEN_ROLLUP + [{"__typename": "CheckRun", "name": "docs", "status": "COMPLETED",
                                  "conclusion": "SKIPPED"}]
        code, result, _ = self.run_check({"pr": pr(rollup), "check_runs": [check_run("test")],
                                          "workflow_runs": [workflow_run("test")]})
        self.assertEqual((code, result["status"]), (0, "success"))
        self.assertEqual(result["head"], HEAD)

    def test_legacy_status_without_actions_is_success(self):
        rollup = [{"__typename": "StatusContext", "context": "ci/legacy", "state": "SUCCESS"}]
        code, result, _ = self.run_check({"pr": pr(rollup)})
        self.assertEqual((code, result["status"]), (0, "success"))

    def test_expected_legacy_status_is_pending(self):
        rollup = GREEN_ROLLUP + [{"__typename": "StatusContext", "context": "required", "state": "EXPECTED"}]
        code, result, _ = self.run_check({"pr": pr(rollup), "check_runs": [check_run("test")]})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_moved_head_or_closed_pr_is_not_judged(self):
        for scenario in ({"pr": pr(GREEN_ROLLUP, head="b" * 40)}, {"pr": pr(GREEN_ROLLUP, state="CLOSED")}):
            with self.subTest(pr=scenario["pr"]):
                code, result, _ = self.run_check(scenario)
                self.assertEqual((code, result["status"]), (3, "head_moved"))

    def test_gh_failure_is_a_tool_error(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "fail": {"pr view": {"code": 1,
                                                                                      "stderr": "HTTP 502"}}})
        self.assertEqual((code, result["status"]), (4, "tool_error"))
        self.assertIn("HTTP 502", " ".join(result["reasons"]))

    def test_gh_user_token_reaches_gh_but_never_the_output(self):
        log = self.tmp / "calls.jsonl"
        secret = "private-token-value-123"
        code, result, proc = self.run_check(
            {"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")], "token": secret, "log": str(log),
             "fail": {"api repos/owner/repo/actions/runs?head_sha=" + HEAD + "&per_page=100":
                      {"code": 1, "stderr": "denied for $GH_TOKEN"}}},
            "--gh-user", "someone")
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(calls[0]["args"][:2], ["auth", "token"])
        self.assertTrue(all(call["token"] == secret for call in calls[1:]))
        self.assertNotIn(secret, proc.stdout + proc.stderr)

    def test_actions_failure_is_a_tool_error_and_redacts_the_token(self):
        secret = "private-token-value-456"
        code, result, proc = self.run_check(
            {"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")], "token": secret,
             "fail": {"api repos/owner/repo/actions/runs?head_sha=" + HEAD + "&per_page=100":
                      {"code": 1, "stderr": "denied for $GH_TOKEN"}}},
            "--gh-user", "someone")
        self.assertEqual((code, result["status"]), (4, "tool_error"))
        self.assertNotIn(secret, proc.stdout + proc.stderr)
        self.assertIn("[REDACTED]", " ".join(result["reasons"]))


if __name__ == "__main__":
    unittest.main()
