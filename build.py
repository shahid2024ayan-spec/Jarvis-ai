"""Build dist/jarvis.pyz, a single file that runs with: python jarvis.pyz"""
import shutil
import tempfile
import zipapp
from pathlib import Path

root = Path(__file__).parent
with tempfile.TemporaryDirectory() as tmp:
    shutil.copytree(root / "jarvis", Path(tmp) / "jarvis",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (root / "dist").mkdir(exist_ok=True)
    zipapp.create_archive(tmp, root / "dist/jarvis.pyz", "/usr/bin/env python3",
                          "jarvis.__main__:main")
print("Built dist/jarvis.pyz")
