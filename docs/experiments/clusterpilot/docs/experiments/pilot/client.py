"""Owner-side commands for isolated experiments only."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from pilot_mcp import BIN, Client

def command(*args):
    raw = subprocess.check_output([BIN, "pilot", *map(str, args)],
                                  timeout=65 if args[0] == "explain" else 20)
    return json.loads(raw)
