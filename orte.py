"""Wo die CAD-Werkzeuge liegen."""
import os
WERKZEUG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "werkzeug")
SPRACHE = ["en" if os.environ.get("STUDIO_SPRACHE") == "en" else "de"]                 # Sprache der Oberfläche, die App stellt sie auch im Betrieb um
