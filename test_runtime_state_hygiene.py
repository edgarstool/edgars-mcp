"""執行期產物不得進版控的回歸測試。

`.wrangler/`（wrangler dev / miniflare 狀態）、`*.bak.*` 快照與
`logs/` 狀態檔都會在每次本機啟動時重建；一旦被追蹤，git status 會
被機器專屬狀態弄髒，clone 也會帶入過期快取。此測試在乾淨 checkout
上執行；沒有 .git 的環境（例如原始碼壓縮包）自動跳過。
"""

import os
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
HAS_GIT = (REPO_ROOT / ".git").exists()

RUNTIME_STATE_PATHS = [
    "agents-starter/.wrangler/state/v3/cache/miniflare-CacheObject/metadata.sqlite",
    "server_http.py.bak.20261004-mcp-output",
    "logs/cache-trace-rotation-status.json",
    ".env",
    ".vscode/settings.json",
]


def _git(*args):
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


@unittest.skipUnless(HAS_GIT, "requires a git checkout")
class RuntimeStateHygieneTests(unittest.TestCase):
    def test_generated_runtime_paths_are_gitignored(self):
        for path in RUNTIME_STATE_PATHS:
            with self.subTest(path=path):
                result = _git("check-ignore", "--no-index", "--quiet", path)
                self.assertEqual(
                    0,
                    result.returncode,
                    f"{path} is not covered by .gitignore: {result.stderr.strip()}",
                )

    def test_no_runtime_state_or_backup_artifacts_are_tracked(self):
        result = _git("ls-files", "-z")
        self.assertEqual(0, result.returncode, result.stderr)
        tracked = [path for path in result.stdout.split("\0") if path]
        offenders = [
            path
            for path in tracked
            if ".wrangler/" in path
            or ".bak." in path
            or path.endswith(".bak")
            or path == "logs/cache-trace-rotation-status.json"
        ]
        self.assertEqual([], offenders, f"generated artifacts tracked in git: {offenders}")


if __name__ == "__main__":
    unittest.main()
