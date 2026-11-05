import sys
from pathlib import Path

# The processing code is plain modules in src/processing, the same way train.py and metrics.py import it
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "processing"))
