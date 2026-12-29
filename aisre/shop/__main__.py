"""Start our practice shop, with its customers. It runs until Ctrl C, and then the good version is back.

    uv run python -m aisre.shop
"""

import argparse
import sys
from pathlib import Path

from aisre.foundation.refused import Refused
from aisre.foundation.settings import PRACTICE_SHOP
from aisre.shop.keeper import run


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m aisre.shop", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", type=Path, default=PRACTICE_SHOP, help="our practice shop, or a copy of it in tmp/. Every other folder is refused")
    parser.add_argument("--port", type=int, default=8071, help="the shop's. The card company gets the next one")
    parser.add_argument("--door", type=int, default=8070, help="where the page asks how the shop is doing")
    asked = parser.parse_args()
    try:
        run(asked.folder, asked.port, asked.door)
    except Refused as no:
        print(no, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
