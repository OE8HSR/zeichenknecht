"""All languages are complete, and every text the programs use exists."""
import json
import os
import re

from rig import SRC, check, finish

import config
import messages

STATIC = os.path.join(SRC, "static")


def load(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


LANGUAGES = [l for l in config.LANGUAGES if l != "auto"]
texts = {l: json.loads(load(f"{STATIC}/locales/{l}.json")) for l in LANGUAGES}
en = texts["en"]
check("no empty text", all(v.strip() for t in texts.values() for v in t.values()))
check("English and German are there", {"en", "de"} <= set(LANGUAGES))
holes = lambda s: sorted(re.findall(r"\{\w+\}", s))
for l, other in texts.items():
    check(f"{l}: same keys as English", set(en) == set(other), str(set(en) ^ set(other)))
    wrong = [k for k in en if holes(en[k]) != holes(other[k])]
    check(f"{l}: same placeholders", not wrong, str(wrong))
tags = re.search(r"LANGUAGE_TAG = \{(.*?)\}", load(STATIC + "/core.js")).group(1)
check("the page knows all languages", re.findall(r"(\w+):", tags) == LANGUAGES, tags)

python = "".join(load(f"{SRC}/{f}") for f in os.listdir(SRC) if f.endswith(".py"))
pages = "".join(load(f"{STATIC}/{f}") for f in os.listdir(STATIC) if f.endswith((".js", ".html")))
groups = "|".join(sorted({k.split(".")[0] for k in en if "." in k}))
used = set(re.findall(rf'"((?:{groups})\.\w+)"', python + pages))
used |= set(re.findall(r'data-t(?:-title|-aria)?="([\w.]+)"', pages)) | set(re.findall(r'\bt\("([\w.]+)"', pages))
used = {k for k in used if not k.endswith(("_", ".", ".js", ".json", ".py", ".sock", ".service"))}
check("every text that is used exists", used <= set(en), str(used - set(en)))

# keys that are put together while running
used |= {f"language.{l}" for l in config.LANGUAGES} | {f"lift.{l}" for l in config.PEN_LIFTS}
used |= {f"state.{s}" for s in re.findall(r'self\.state = "(\w+)"', python)} | {"state.saxi_on", "state.saxi_starting"}
used |= {f"tab.{t}" for t in re.findall(r'data-tab="(\w+)"', pages)}
used |= {f"system.{p}{a}" for p in ("", "ask_") for a in ("reboot", "poweroff")}
used |= {k for k in en if k.startswith("color.") or k.endswith(".one")}
check("composed texts exist", used <= set(en), str(used - set(en)))
check("no text is left over", not set(en) - used, str(set(en) - used))
check("English text for the log", messages.text(messages.msg("motor.done", layer="gold")) == "“gold” is finished.")
inner = messages.msg("motor.progress_saved", reason=messages.msg("link.lost"))
check("message inside a message", messages.text(inner).startswith("The USB connection"))

check("wrong settings are replaced", config.clean({"model": "x", "language": "fr", "idleOff": "60"}) == config.DEFAULTS)
check("good settings are kept", config.clean({"model": "a3", "language": "de"})["model"] == "a3")
for name, m in config.MODELS.items():
    check(f"{name}: long side runs along the rail", m["size"][0] > m["size"][1] and len(m["paper"]) == 2)
# All scripts share one page: a name that is declared twice leaves the page empty
names = [n for f in sorted(os.listdir(SRC + "/static")) if f.endswith(".js")
         for n in re.findall(r"^(?:async )?(?:const|let|class|function\*?) (\w+)", open(f"{SRC}/static/{f}", encoding="utf-8").read(), re.M)]
double = sorted({n for n in names if names.count(n) > 1})
check("no name is declared twice in the scripts", len(names) > 50 and not double, str(double))
finish()
