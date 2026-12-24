"""Settings that belong to the machine, not to a drawing: AxiDraw model, language, pen lift."""
import json
import os

# Travel in mm as published by the manufacturer. "paper" is the format a new drawing starts with.
MODELS = {
    "v3": {"name": "AxiDraw V2, V3, SE/A4", "size": [300.0, 218.0], "paper": [210.0, 297.0]},
    "a3": {"name": "AxiDraw V3/A3, SE/A3", "size": [430.0, 297.0], "paper": [297.0, 420.0]},
    "xlx": {"name": "AxiDraw V3 XLX", "size": [595.0, 218.0], "paper": [210.0, 297.0]},
    "a2": {"name": "AxiDraw SE/A2", "size": [594.0, 432.0], "paper": [420.0, 594.0]},
    "a1": {"name": "AxiDraw SE/A1", "size": [864.0, 594.0], "paper": [594.0, 841.0]},
    "b6": {"name": "AxiDraw V3/B6", "size": [190.0, 140.0], "paper": [125.0, 176.0]},
    "mini": {"name": "AxiDraw MiniKit", "size": [160.0, 101.6], "paper": [100.0, 150.0]},
}
LANGUAGES = ("auto", "en", "de")
PEN_LIFTS = ("standard", "brushless")
IDLE_MINUTES = (15, 30, 60, 120)
# "model" stays empty until somebody picks one. Until then the smallest common travel applies.
DEFAULTS = {"language": "auto", "model": "", "penLift": "standard", "idleOff": 60}
FALLBACK_MODEL = "v3"


def path(data):
    return os.path.join(data, "config.json")


def clean(raw):
    """Keep known keys with allowed values, use defaults for everything else."""
    raw = raw if isinstance(raw, dict) else {}
    allowed = {"language": LANGUAGES, "model": ("", *MODELS), "penLift": PEN_LIFTS, "idleOff": IDLE_MINUTES}
    return {k: raw[k] if raw.get(k) in allowed[k] else v for k, v in DEFAULTS.items()}


def load(data):
    try:
        with open(path(data)) as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def model(cfg):
    return MODELS[cfg["model"] or FALLBACK_MODEL]
