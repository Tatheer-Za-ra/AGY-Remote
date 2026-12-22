"""Packages the extension .vsix while stripping GitHub-only sections (such as ## 🎬 Demo) from README.md."""

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"


def strip_github_only_sections(text: str) -> str:
    return re.sub(r"\n*---\n+## 🎬 Demo[\s\S]*?\n---\n*", "\n\n---\n\n", text.replace("\r\n", "\n"), count=1)


def main() -> int:
    original = README_PATH.read_text(encoding="utf-8")
    cleaned = strip_github_only_sections(original)
    vsce_cmd = "npx.cmd" if os.name == "nt" else "npx"

    try:
        if cleaned != original:
            README_PATH.write_text(cleaned, encoding="utf-8")
        proc = subprocess.run([vsce_cmd, "@vscode/vsce", "package", "--no-dependencies"], cwd=ROOT)
        return proc.returncode
    finally:
        README_PATH.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
