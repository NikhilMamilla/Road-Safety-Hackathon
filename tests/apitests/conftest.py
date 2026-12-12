import sys
from pathlib import Path

# the service package lives at the repository root (api/), next to src/; make it importable under plain pytest
ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
