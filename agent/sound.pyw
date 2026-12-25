"""Runs pc.py without a window. What the program has to say is in sound.log. If it stops, it starts again; a second copy
stops right away."""
import ctypes
import os
import runpy
import sys
import time
import traceback

here = os.path.dirname(os.path.abspath(__file__))
os.chdir(here)
sys.path.insert(0, here)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
lock = kernel.CreateMutexW(None, False, "LichtShowGeluid")
if ctypes.get_last_error() == 183:  # already running
    sys.exit()
sys.argv = ["pc.py"]
while True:
    with open("sound.log", "w", encoding="utf8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            runpy.run_path("pc.py", run_name="__main__")
        except SystemExit as e:
            print(e)
        except BaseException:
            traceback.print_exc()
        time.sleep(15)
