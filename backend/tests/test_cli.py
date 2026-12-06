"""The console script must be installed and runnable.

This guards the packaging itself: a wrong `[project.scripts]` path or a
package that is not installed fails here, not on first use.
"""

import shutil
import subprocess
from importlib.metadata import version


def test_console_script_reports_installed_version() -> None:
    exe = shutil.which("fanchive")
    assert exe is not None, "console script `fanchive` is not on PATH; run via `uv run pytest`"

    result = subprocess.run([exe, "--version"], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"fanchive {version('fanchive')}"
