"""From a project, run python -IB /path/to/wh.py or the installed zipapp."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from windyharness.cli import main
    raise SystemExit(main())
