"""Top-level PyInstaller entry point.

PyInstaller runs the entry script as a top-level __main__ module with no
parent package, so it must NOT use relative imports. The previous entry
(src/clash_clone/__main__.py with `from .app import main`) crashed on the
user's machine with "attempted relative import with no known parent
package". Keep this file at src/ level and import absolutely; spec
pathex includes src/ so clash_clone resolves.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from clash_clone.app import main

if __name__ == "__main__":
    raise SystemExit(main())
