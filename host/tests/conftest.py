import os
import sys

HOST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HOST)                      # import target_paths, serial_link, ... from host/
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # fake_esp32
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
