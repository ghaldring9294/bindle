"""Tests for bin/bindle. Run: python3 -m unittest discover -s tests

`claude` is replaced by tests/fake_claude, so nothing here touches the machine's real plugin state.
tests/e2e.sh runs the same flow against the real CLI."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bindle  # noqa: E402
import bindle.global_rules  # noqa: E402
import bindle.machine  # noqa: E402


def git_bash():
    """The bash Claude Code runs hooks with: Git Bash on Windows (not WSL's bash.exe, which comes first on PATH)."""
    if os.name == "nt":
        for p in (Path(os.environ.get("ProgramFiles", r"C:\\Program Files")) / "Git" / "bin" / "bash.exe",):
            if p.exists():
                return str(p)
    return "bash"


def rmtree(path):
    """Deletes a folder; git marks object files read-only, which Windows refuses to delete without a chmod."""
    import stat
    def onerror(func, p, _):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onerror=onerror)


class BindleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.log = self.tmp / "claude.log"
        self.env = {
            "BINDLE_CLAUDE": str(HERE / "fake_claude"),
            "FAKE_CLAUDE_LOG": str(self.log),
            "BINDLE_HOME": str(self.tmp / "bindles"),  # never the real ~/bindles
            "BINDLE_UPDATE_CHECK": "off",  # never fetch from the network; ReleaseCheckTest covers it against a local remote
            "CLAUDE_CONFIG_DIR": str(self.tmp / "claude-config"),  # never the real user CLAUDE.md
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        self.saved = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = bindle.main([str(a) for a in args])
        return code, out.getvalue() + err.getvalue()

    def make_bindle(self, name):
        code, out = self.run_cli("new", name, "--at", self.tmp / f"bindle-{name}")
        self.assertEqual(code, 0, out)
        return self.tmp / f"bindle-{name}"

    def folder(self, name="root"):
        f = self.tmp / name
        f.mkdir(exist_ok=True)
        return f

    def settings(self, folder):
        return json.loads((folder / ".claude" / "settings.local.json").read_text(encoding="utf-8"))

    def run_bindle_hook(self, b, folder, command, env=None):
        """Runs a bindle's hook the way a session does: bash on its hooks/run, which finds bindle through
        bindle.path in the bindles folder (here, this repo) and runs bin/bindle-hook."""
        bindle.core.write_bindle_path(always=True)
        env = {**(os.environ if env is None else env), "CLAUDE_PLUGIN_ROOT": str(b), "CLAUDE_PROJECT_DIR": str(folder)}
        return subprocess.run([git_bash(), (Path(b) / "hooks/run").as_posix(), command], env=env, capture_output=True, text=True)

    def claude_calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
