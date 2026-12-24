"""Run one tool with the shared data store switched on.   python -m hub.launch darvas scanner.run --mode auto"""
import atexit
import json
import os
import runpy
import sys

from hub import feed


def main():
    tool, target, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    home = feed.ROOT if tool == "wave" else feed.ROOT / "tools" / tool
    os.chdir(home)
    # the tool must see its own folders first, not the repo root's (several have a tests/ or core/)
    root = str(feed.ROOT)
    sys.path[:] = [p for p in sys.path if p not in ("", root)]
    sys.path.insert(0, str(home / os.path.dirname(target)) if target.endswith(".py") else str(home))
    feed.install()
    atexit.register(lambda: print("[feed]", json.dumps({k: v for k, v in feed.STATS.items() if v})))
    sys.argv = [target] + args
    if target.endswith(".py"):
        runpy.run_path(str(home / target), run_name="__main__")
    else:
        runpy.run_module(target, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
