#!/usr/bin/env python3
"""Run pm2mine straight from the skill folder, with nothing to install but its
three libraries: pip install pandas pyyaml openpyxl
"""

from pm2mine.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
