"""Messages for people. The programs only pass keys, the browser translates them.

A message looks like {"key": "motor.done", "args": {"layer": "gold"}}. All texts live in
static/locales/*.json, so there is one place to edit and one file per language.
"""
import json
import os

LOCALES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "locales")
_english = {}


def msg(key, **args):
    return {"key": key, "args": args} if args else {"key": key}


def text(m):
    """English text of a message, for the log."""
    if not isinstance(m, dict):
        return str(m)
    if not _english:
        try:
            with open(os.path.join(LOCALES, "en.json"), encoding="utf-8") as f:
                _english.update(json.load(f))
        except (OSError, ValueError):
            pass
    out = _english.get(m["key"], m["key"])
    for k, v in m.get("args", {}).items():
        out = out.replace("{" + k + "}", text(v))
    return out


class Fault(Exception):
    """An error with a message that can be translated."""

    def __init__(self, key, **args):
        self.message = msg(key, **args)
        super().__init__(key)

    def __str__(self):
        return text(self.message)


def describe(e):
    """Message for any exception."""
    return e.message if isinstance(e, Fault) else msg("error.internal", detail=str(e) or repr(e))
