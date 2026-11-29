"""`python -m pianoviz.app`; the desktop shortcut calls `main()` from a windowed Python (no console)."""

import sys

from . import DATA_DIR, run


def main() -> None:
    if sys.stderr is None:  # started without a console: keep messages and errors in a log file
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(DATA_DIR / "app.log", "a", encoding="utf-8", buffering=1)
    run()


if __name__ == "__main__":
    main()
