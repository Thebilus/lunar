#!/usr/bin/env python3
"""LunarGround-Forge entry point.

    python3 forge.py run --hours 0.2 --resume
    python3 forge.py status
    python3 forge.py report --now
    python3 forge.py stop

Nothing here needs a network connection or a third-party package.
"""

import sys

from forge.cli import main

if __name__ == "__main__":
    sys.exit(main())
