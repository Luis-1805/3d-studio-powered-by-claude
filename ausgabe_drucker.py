"""Startet ausgabe.py aus den CAD-Werkzeugen (orte.py) für Skript-Projekte, erzeugt die 3MF aber für den im Studio gewählten Drucker (Umgebungsvariable STUDIO_DRUCKER)."""
import os, runpy, subprocess, sys
HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HIER); from orte import WERKZEUG as W; _run = subprocess.run
def run(a, *r, **k): return _run([os.path.join(HIER, "mach3mf.py") if os.path.basename(str(x)) == "make3mf.py" else x for x in a], *r, **k)
subprocess.run = run; sys.argv[0] = os.path.join(W, "ausgabe.py"); sys.path[0] = W; runpy.run_path(sys.argv[0], run_name="__main__")
