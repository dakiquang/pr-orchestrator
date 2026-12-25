"""Runs the with_limit helper exactly as executors.md prints it, in bash and zsh."""
import os
import re
import shlex
import shutil
import subprocess
import time
import unittest
from pathlib import Path

EXECUTORS = Path(__file__).resolve().parent.parent / "skills" / "pr-orchestrator" / "executors.md"
HELPER = re.search(r"^with_limit\(\) \{\n.*?^\}\n", EXECUTORS.read_text(encoding="utf-8"), re.M | re.S)
SHELLS = [sh for sh in ("bash", "zsh") if shutil.which(sh)]


def run(shell, minutes, command, timer=None):
    """Runs `command` through with_limit with captured output; returns (stdout, seconds).

    `timer` replaces the minutes-based sleep with that many seconds, so a child can install its signal handler before
    the limit fires; the rest of the helper runs exactly as printed."""
    helper = HELPER[0] if timer is None else HELPER[0].replace("$((minutes * 60))", str(timer))
    script = f"{helper}minutes={minutes}\n{command}\n"
    start = time.monotonic()
    result = subprocess.run([shell, "-c", script], capture_output=True, text=True, timeout=30)
    return result.stdout, time.monotonic() - start


class WithLimitTest(unittest.TestCase):
    def test_helper_is_printed_in_executors(self):
        self.assertIsNotNone(HELPER, "executors.md: with_limit() block not found")

    def test_fast_success_returns_at_once_and_passes_stdin(self):
        # A captured shell must reach EOF right after the command ends, not when the timer would fire.
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 1, "echo hello | with_limit cat; echo rc=$?")
                self.assertEqual(out, "hello\nrc=0\n")
                self.assertLess(seconds, 10)

    def test_failure_status_is_returned(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, _ = run(shell, 1, "with_limit sh -c 'exit 7' || echo failed=$?")
                self.assertEqual(out, "failed=7\n")

    def test_run_past_the_limit_is_stopped(self):
        # minutes=0 makes the timer fire at once, so the stop path runs without waiting a minute.
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 0, "with_limit sleep 20 2>/dev/null; echo rc=$?")
                self.assertEqual(out, "rc=124\n")
                self.assertLess(seconds, 10)

    def test_child_that_exits_zero_on_term_still_times_out(self):
        # `codex exec` exits 0 on SIGTERM; a run stopped at the limit must still fail with 124, never read as done.
        child = "sh -c 'trap \"exit 0\" TERM; while :; do sleep 1; done'"
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 0, f"with_limit {child}; echo rc=$?", timer=2)
                self.assertEqual(out, "rc=124\n")
                self.assertLess(seconds, 10)

    def test_child_that_ignores_term_is_killed_after_the_grace(self):
        child = "python3 -c 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)'"
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 0, f"with_limit {child}; echo rc=$?", timer=1)
                self.assertEqual(out, "rc=124\n")
                self.assertLess(seconds, 25)

    def test_children_of_the_stopped_command_are_stopped_too(self):
        marker = "sleep 47"
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, _ = run(shell, 0, f"with_limit sh -c '{marker} & wait'; echo rc=$?", timer=2)
                self.assertEqual(out, "rc=124\n")
                time.sleep(0.5)
                # -x: the whole command line, so shells that merely mention the marker do not match.
                left = subprocess.run(["pgrep", "-fx", marker], capture_output=True, text=True).stdout.split()
                self.assertEqual(left, [], f"{marker} outlived the limit")

    def test_child_that_ignores_term_dies_even_when_the_command_exits_at_once(self):
        # Codex exits on SIGTERM at once; a child of it that ignores SIGTERM must still get SIGKILL before the return.
        marker = "time.sleep(59)"
        child = f'python3 -c "import signal, time; signal.signal(15, signal.SIG_IGN); {marker}"'
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 0, f"with_limit sh -c '{child} & while :; do sleep 1; done'; echo rc=$?",
                                   timer=2)
                self.assertEqual(out, "rc=124\n")
                self.assertLess(seconds, 25)
                ps = subprocess.run(["ps", "-A", "-o", "command="], capture_output=True, text=True).stdout
                self.assertFalse(any(marker in line and "python" in line for line in ps.splitlines()),
                                 "a child that ignores SIGTERM outlived with_limit")

    def test_deeper_descendants_are_stopped_too(self):
        # Codex runs as node -> native binary -> tool command, so the commands it starts are never direct children.
        # The last level ignores SIGTERM, so only the timer's SIGKILL can end it.
        # The marker carries this run's PID: the cleanup below must never kill another process.
        marker = f"time.sleep(58.{os.getpid()}1)"
        leaf = f"import signal, time; signal.signal(15, signal.SIG_IGN); {marker}"
        middle = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {leaf!r}])"
        top = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {middle!r}])"
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 0, f"with_limit python3 -c {shlex.quote(top)}; echo rc=$?", timer=3)
                ps = subprocess.run(["ps", "-A", "-o", "pid=,command="], capture_output=True, text=True).stdout
                left = [line.split()[0] for line in ps.splitlines() if marker in line and "ython" in line]
                for pid in left:
                    subprocess.run(["kill", "-KILL", pid])
                self.assertEqual(out, "rc=124\n")
                self.assertLess(seconds, 25)
                self.assertEqual(left, [], "a deeper descendant outlived with_limit")

    def test_process_started_during_the_grace_is_stopped_too(self):
        # The loop survives SIGTERM and starts a new sleep after the first tree was recorded.
        marker = f"sleep 46.{os.getpid()}1"
        for shell in SHELLS:
            with self.subTest(shell=shell):
                out, seconds = run(shell, 0, f"with_limit sh -c 'trap : TERM; while :; do {marker}; done'; echo rc=$?",
                                   timer=2)
                left = subprocess.run(["pgrep", "-fx", marker], capture_output=True, text=True).stdout.split()
                for pid in left:
                    subprocess.run(["kill", "-KILL", pid])
                self.assertEqual(out, "rc=124\n")
                self.assertLess(seconds, 25)
                self.assertEqual(left, [], "a process started during the grace outlived with_limit")


if __name__ == "__main__":
    unittest.main()
