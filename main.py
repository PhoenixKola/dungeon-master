"""Dungeon Master Agent - single entry point.

Launches the Kivy build on Android (where buildozer looks for exactly this
file) and the Tkinter desktop build everywhere else. One entry point keeps
packaging honest: there is no second `main` to drift out of sync.

Force either build explicitly:
    python main.py --mobile
    python main.py --desktop
"""

import os
import sys


def _is_android():
    # The standard probe: python-for-android sets these in the APK runtime.
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def main():
    argv = sys.argv[1:]
    if "--mobile" in argv or (_is_android() and "--desktop" not in argv):
        from mobile.app import DungeonMasterApp
        DungeonMasterApp().run()
        return
    from ui import run_app
    run_app()


if __name__ == "__main__":
    main()
