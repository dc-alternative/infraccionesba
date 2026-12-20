"""Arranque local incluso con Python aislado en Windows."""
import sys
from pathlib import Path

raiz = Path(__file__).resolve().parent
sys.path.insert(0, str(raiz / "src"))
sys.path.insert(1, str(raiz / ".venv" / "portal"))
from infraccionesba.__main__ import main

if __name__ == "__main__":
    main()
