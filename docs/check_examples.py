#!/usr/bin/env python3
"""Compare the README and docs/ with the source. Standard library only."""
import ast
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "ovos_media_plugin_ffplay"
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
ERRORS = []
COUNTS = {}


def check(what, got, want, where):
    COUNTS[what] = COUNTS.get(what, 0) + 1
    if got != want:
        ERRORS.append(f"{where}: {what}: page has {got!r}, source has {want!r}")


def tables(first_column):
    """(page name, rows) for each table whose first header cell is first_column."""
    for page in PAGES:
        for block in re.findall(r"(?:^\|.*\n)+", page.read_text(), re.M):
            rows = [[c.strip().strip("`") for c in line.strip("|").split("|")]
                    for line in block.splitlines()]
            if rows[0][0] == first_column:
                yield page.name, rows[2:]


def fences(language):
    for page in PAGES:
        for body in re.findall(rf"^```{language}\n(.*?)^```", page.read_text(), re.S | re.M):
            yield page.name, body


def only(found, what):
    found = list(found)
    if not found:
        ERRORS.append(f"no {what} found in the pages")
    return found


def tree(name):
    return ast.parse((PKG / name).read_text())


def config_reads(name):
    """{key: default} of each self.config.get(key, default) call."""
    return {n.args[0].value: n.args[1].value for n in ast.walk(tree(name))
            if isinstance(n, ast.Call) and ast.unparse(n.func) == "self.config.get"}


def functions(cls_name, file):
    cls = next(n for n in tree(file).body if isinstance(n, ast.ClassDef) and n.name == cls_name)
    return {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}


def signature(func):
    args = [a.arg for a in func.args.args[1:]]
    defaults = [ast.unparse(d) for d in func.args.defaults]
    first = len(args) - len(defaults)
    parts = [a if i < first else f"{a}={defaults[i - first]}" for i, a in enumerate(args)]
    return f"{func.name}({', '.join(parts)})"


project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
entry_points = project["entry-points"]

# entry points
for page, rows in only(tables("Group"), "entry point table"):
    got = sorted(tuple(c.strip("`") for c in r[:3]) for r in rows)
    want = sorted((g, n, t) for g, e in entry_points.items() for n, t in e.items())
    check("entry points", got, want, page)

# configuration keys and defaults
reads = config_reads("__init__.py")
check("config keys of both backends", config_reads("audio.py"), reads, "audio.py")
for page, rows in only(tables("Key"), "key table"):
    check("config defaults", {r[0]: json.loads(r[1]) for r in rows}, reads, page)

load = next(n for n in tree("audio.py").body
            if isinstance(n, ast.FunctionDef) and n.name == "load_service")
types = next(ast.literal_eval(n.comparators[0]) for n in ast.walk(load)
             if isinstance(n, ast.Compare) and isinstance(n.ops[0], ast.In))
active = next(n.args[1].value for n in ast.walk(load)
              if isinstance(n, ast.Call) and n.args
              and getattr(n.args[0], "value", None) == "active")
for page, rows in only(tables("Entry key"), "legacy entry table"):
    cells = {r[0]: r for r in rows}
    check("legacy types", sorted(re.findall(r"`(\w+)`", cells["type"][2])),
          sorted(types), page)
    check("active default", json.loads(cells["active"][1]), active, page)

# URI schemes
for file, cls in (("__init__.py", "FFPlayOCPAudioService"), ("audio.py", "FFPlayAudioService")):
    uris = ast.literal_eval(functions(cls, file)["supported_uris"].body[-1].value)
    for page, rows in only(tables("URI scheme"), "URI table"):
        check("URI schemes", [r[0] for r in rows], uris, f"{page} / {file}")

# events
events = {n.attr for n in ast.walk(tree("__init__.py")) if isinstance(n, ast.Attribute)
          and ast.unparse(n.value) == "PlaybackEvent"}
for page, rows in only(tables("Event"), "event table"):
    check("events", sorted(r[0] for r in rows), sorted(events), page)

# player API
player = functions("FFPlayAudioPlayer", "ffplay.py")
properties = {n for n, f in player.items()
              if any(ast.unparse(d) == "property" for d in f.decorator_list)}
methods = {signature(f) for n, f in player.items()
           if not n.startswith("_") and n not in properties}
for page, rows in only(tables("Method"), "method table"):
    check("methods", sorted(r[0] for r in rows), sorted(methods), page)
for page, rows in only(tables("Property"), "property table"):
    check("properties", sorted(r[0] for r in rows), sorted(properties), page)
aliases = {t.targets[0].id: len(t.value.slice.elts[0].elts) for t in tree("ffplay.py").body
           if isinstance(t, ast.Assign) and ast.unparse(t.value).startswith("Callable[")}
callbacks = {a.arg: aliases[a.annotation.slice.id] for a in player["__init__"].args.args[1:]}
for page, rows in only(tables("Callback"), "callback table"):
    got = {r[0]: 0 if r[1] == "none" else len(r[1].split(",")) for r in rows}
    check("callbacks", got, callbacks, page)

cmd = [n.value for n in ast.walk(player["_start"])
       if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.match(r"-[a-z]", n.value)]
for page, rows in only(tables("ffplay option"), "option table"):
    check("ffplay options", sorted(r[0] for r in rows), sorted(cmd), page)

# JSON examples
module = next(iter(entry_points["opm.media.audio"]))
short = module.split("-plugin-", 1)[1]
for page, body in only(fences("json"), "JSON block"):
    conf = json.loads(body)
    media = conf.get("media", {})
    for name in media.get("preferred_audio_services", []):
        check("preferred name", name in (module, short), True, page)
    for entry in media.get("audio_players", {}).values():
        check("module", entry["module"], module, page)
        for key in set(entry) - {"module"}:
            check("entry value", entry[key], reads.get(key), page)
    audio = conf.get("Audio", {})
    for entry in audio.get("backends", {}).values():
        check("legacy type", entry["type"] in types, True, page)
        for key in set(entry) - {"type", "active"}:
            check("entry value", entry[key], reads.get(key), page)
    if "default-backend" in audio:
        check("default backend", audio["default-backend"] in audio["backends"], True, page)

# Python examples: they parse, and each name on the player exists
init_args = set(callbacks)
for page, body in only(fences("python"), "Python block"):
    for node in ast.walk(ast.parse(body)):
        if isinstance(node, ast.ImportFrom) and node.module.startswith(PKG.name):
            path = ROOT / Path(*node.module.split("."))
            names = {getattr(n, "name", None) for n in ast.parse(path.with_suffix(".py").read_text()).body}
            for alias in node.names:
                check("import", alias.name in names, True, page)
        if isinstance(node, ast.Attribute) and ast.unparse(node.value) == "player":
            check("player attribute", node.attr in player, True, f"{page} .{node.attr}")
        if isinstance(node, ast.Call):
            func = ast.unparse(node.func)
            if func == "FFPlayAudioPlayer":
                for kw in node.keywords:
                    check("constructor argument", kw.arg in init_args, True, page)
            elif func.startswith("player.") and func[7:] in player:
                args = {a.arg for a in player[func[7:]].args.args}
                for kw in node.keywords:
                    check("call argument", kw.arg in args, True, page)

# install line and dependency range
for page, body in only(fences("bash"), "bash block"):
    for line in body.splitlines():
        if line.startswith("uv pip install") and "-e " not in line:
            check("install line", line,
                  f"uv pip install --prerelease=allow {project['name']}", page)
opm = next(d for d in project["dependencies"] if d.startswith("ovos-plugin-manager"))
floor, ceiling = re.match(r"ovos-plugin-manager>=([\w.]+),<(\d+)", opm).groups()
found = re.search(r"`ovos-plugin-manager` ([\w.]+) or later, below (\d+)\.",
                  (ROOT / "README.md").read_text())
check("plugin manager range", found and found.groups(), (floor, ceiling), "README.md")

for what, count in sorted(COUNTS.items()):
    print(f"compared {count:2d}  {what}")
for error in ERRORS:
    print("DIFF", error)
print(f"differences: {len(ERRORS)}")
sys.exit(1 if ERRORS else 0)
