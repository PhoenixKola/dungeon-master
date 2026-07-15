"""
Dungeon Master - Mobile (Kivy) Edition
Run this file to launch the touch-friendly mobile version.
The desktop Tkinter version is unaffected (run main.py for that).
"""
import sys
from pathlib import Path

# Ensure project root is on path for engine imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from mobile.app import DungeonMasterApp


def main():
    DungeonMasterApp().run()


if __name__ == "__main__":
    main()
