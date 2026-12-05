"""Create .env from .env.example and fill every empty *_PASSWORD with a random value.

Does nothing when .env already exists, so secrets are never rotated by accident.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    target = ROOT / ".env"
    if target.exists():
        print(".env already exists, leaving it unchanged")
        return 0
    lines = []
    for line in (ROOT / ".env.example").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#") and key.endswith("PASSWORD") and not value.strip():
            line = f"{key}={secrets.token_urlsafe(18)}"
        lines.append(line)
    target.write_text("\n".join(lines) + "\n")
    os.chmod(target, 0o600)
    print("Wrote .env with random local secrets (mode 600)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
