"""Discovery and loading of WAM 2 plugin folders from ``models/wam2/``.

A plugin folder (see ``models/wam2/README.md``) contains at least a WAM 2
descriptor — ``descriptor.json`` or ``descriptor.js`` (an ES module exporting
the descriptor object) — and normally an entry ES module (``index.js``, older
plugins: ``main.js``).  For offline rendering inside ComfyUI a plugin may also
ship a Python fallback renderer ``render.py`` and, later (milestone M3), a
portable ``dsp.wasm``.

Plugin store root resolution (first match wins):

1. ``$COMFYUI_WAM2_MODELS_DIR``
2. ``ComfyUI/models/wam2`` when running inside ComfyUI (``folder_paths``)
3. ``<repo>/models/wam2``
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STORE = REPO_ROOT / "models" / "wam2"

DESCRIPTOR_FILES = ("descriptor.json", "descriptor.js")
ENTRY_FILES = ("index.js", "main.js")
RENDER_FILE = "render.py"
WASM_FILES = ("dsp.wasm", "plugin.wasm")


class RegistryError(Exception):
    """Base error for plugin-store problems."""


class PluginNotFoundError(RegistryError):
    pass


class DescriptorError(RegistryError):
    pass


@dataclass
class PluginInfo:
    name: str
    path: Path
    descriptor: dict
    entry: Optional[Path] = None
    render: Optional[Path] = None
    wasm: Optional[Path] = None
    extra: dict = field(default_factory=dict)

    @property
    def is_instrument(self) -> bool:
        return bool(self.descriptor.get("isInstrument", False))

    @property
    def uri(self) -> str:
        """Store-relative URI, as recorded in chain manifests."""
        return f"models/wam2/{self.name}"

    def summary(self) -> dict:
        d = self.descriptor
        return {
            "name": self.name,
            "display_name": d.get("name", self.name),
            "vendor": d.get("vendor"),
            "version": d.get("version"),
            "apiVersion": d.get("apiVersion"),
            "isInstrument": self.is_instrument,
            "description": d.get("description"),
            "uri": self.uri,
            "entry": self.entry.name if self.entry else None,
            "has_gui": (self.path / "gui.js").is_file() or (self.path / "gui").is_dir(),
            "has_wasm": self.wasm is not None,
            "offline_render": self.render is not None,
        }


def default_root() -> Path:
    env = os.environ.get("COMFYUI_WAM2_MODELS_DIR")
    if env:
        return Path(env).expanduser()
    try:
        import folder_paths  # type: ignore

        candidate = Path(folder_paths.models_dir) / "wam2"
        if candidate.is_dir():
            return candidate
    except Exception:
        pass
    return DEFAULT_STORE


# --------------------------------------------------------------------------- #
# Descriptor parsing (descriptor.json and descriptor.js)
# --------------------------------------------------------------------------- #

def _scan_balanced_object(text: str, start: int) -> int:
    """Return the index just past the ``{...}`` object starting at ``start``.

    Understands quoted strings (``'`` ``"`` `` ` ``) with backslash escapes and
    JS line/block comments, so braces inside them do not confuse the scan.
    """
    depth = 0
    i = start
    n = len(text)
    in_string = False
    quote = ""
    escaped = False
    while i < n:
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_string = False
            i += 1
            continue
        if ch in "\"'`":
            in_string = True
            quote = ch
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise DescriptorError("unbalanced braces while reading a JS descriptor object")


def _js_object_to_json(blob: str) -> str:
    """Leniently normalise a JS object literal to JSON text.

    Handles: line/block comments, single-quoted strings, bare identifier keys,
    trailing commas, and ``undefined``.  Enough for real-world descriptor.js
    files; anything weirder fails with a parse error and is skipped.
    """
    out: list[str] = []
    i = 0
    n = len(blob)

    def peek_non_ws(j: int) -> str:
        while j < n and blob[j] in " \t\r\n":
            j += 1
        return blob[j] if j < n else ""

    while i < n:
        ch = blob[i]
        if ch == "'":  # single-quoted string -> JSON double-quoted
            i += 1
            buf: list[str] = []
            while i < n:
                c = blob[i]
                if c == "\\" and i + 1 < n:
                    nxt = blob[i + 1]
                    if nxt == "'":
                        buf.append("'")
                    else:
                        buf.append("\\" + nxt)  # \" \\ \n ... stay valid JSON
                    i += 2
                    continue
                if c == "'":
                    i += 1
                    break
                buf.append("\\" + c if c == '"' else c)
                i += 1
            out.append('"' + "".join(buf) + '"')
            continue
        if ch == '"':  # double-quoted string: copy verbatim
            j = i + 1
            escaped = False
            while j < n:
                c = blob[j]
                if escaped:
                    escaped = False
                elif c == "\\":
                    escaped = True
                elif c == '"':
                    j += 1
                    break
                j += 1
            out.append(blob[i:j])
            i = j
            continue
        if ch == "/" and i + 1 < n and blob[i + 1] == "/":
            while i < n and blob[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and blob[i + 1] == "*":
            i += 2
            while i + 1 < n and not (blob[i] == "*" and blob[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if ch == "," and peek_non_ws(i + 1) in ("}", "]"):  # trailing comma
            i += 1
            continue
        if ch.isalpha() or ch in "_$":  # identifier: key or bare value
            j = i + 1
            while j < n and (blob[j].isalnum() or blob[j] in "_$"):
                j += 1
            word = blob[i:j]
            if peek_non_ws(j) == ":":
                out.append('"' + word + '"')
            elif word == "undefined":
                out.append("null")
            else:
                out.append(word)  # true / false / null pass through
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_js_object(text: str) -> dict:
    """Extract the first balanced ``{...}`` object that parses as JSON.

    Handles ``export default {...}``, ``const d = {...}; export default d;``
    and similar descriptor.js shapes seen in the wild.
    """
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        start = match.start()
        try:
            end = _scan_balanced_object(text, start)
        except DescriptorError:
            continue
        blob = text[start:end]
        for candidate in (blob, _js_object_to_json(blob)):
            try:
                obj, _ = decoder.raw_decode(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                return obj
    raise DescriptorError("could not find a JSON descriptor object in descriptor.js")


def parse_descriptor_text(text: str, source: str = "descriptor") -> dict:
    text = text.strip()
    if not text:
        raise DescriptorError(f"{source}: file is empty")
    obj = None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            obj = parsed
    except json.JSONDecodeError:
        pass
    if obj is None:
        obj = _extract_js_object(text)
    if "name" not in obj:
        raise DescriptorError(f"{source}: descriptor has no 'name' field")
    return obj


def parse_descriptor_file(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DescriptorError(f"cannot read {path}: {exc}") from exc
    return parse_descriptor_text(text, source=str(path))


# --------------------------------------------------------------------------- #
# Discovery / loading
# --------------------------------------------------------------------------- #

def discover(root: Optional[str | Path] = None) -> list[PluginInfo]:
    """Scan the plugin store and return plugin infos sorted by folder name.

    Folders with unreadable descriptors are skipped with a warning on stderr so
    one broken download cannot take the whole store down.
    """
    root = Path(root) if root is not None else default_root()
    plugins: list[PluginInfo] = []
    if not root.is_dir():
        return plugins
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        desc_path = None
        for name in DESCRIPTOR_FILES:
            candidate = folder / name
            if candidate.is_file():
                desc_path = candidate
                break
        if desc_path is None:
            continue
        try:
            descriptor = parse_descriptor_file(desc_path)
        except DescriptorError as exc:
            print(f"[comfyui-wasm2] skipping plugin {folder.name!r}: {exc}", file=sys.stderr)
            continue
        entry = next((folder / n for n in ENTRY_FILES if (folder / n).is_file()), None)
        render = folder / RENDER_FILE if (folder / RENDER_FILE).is_file() else None
        wasm = next((folder / n for n in WASM_FILES if (folder / n).is_file()), None)
        plugins.append(
            PluginInfo(
                name=folder.name,
                path=folder,
                descriptor=descriptor,
                entry=entry,
                render=render,
                wasm=wasm,
            )
        )
    return plugins


def plugin_choices(root: Optional[str | Path] = None) -> tuple[str, ...]:
    """Names for the WAMLoader combo widget (placeholder when the store is empty)."""
    names = tuple(p.name for p in discover(root))
    return names if names else ("(no plugins found in models/wam2)",)


def load_plugin(name: str, root: Optional[str | Path] = None) -> PluginInfo:
    store = Path(root) if root is not None else default_root()
    if not name or name.startswith("("):
        raise PluginNotFoundError(
            f"no plugin selected ({name!r}); add a WAM 2 plugin folder under {store} "
            "(see models/wam2/README.md)"
        )
    for plugin in discover(root):
        if plugin.name == name:
            return plugin
    available = ", ".join(p.name for p in discover(root)) or "(none)"
    raise PluginNotFoundError(f"plugin {name!r} not found in {store}; available: {available}")


def load_renderer(plugin: PluginInfo) -> Optional[ModuleType]:
    """Import a plugin's ``render.py`` offline renderer, or None if absent."""
    if plugin.render is None:
        return None
    module_name = f"comfyui_wam2_render_{re.sub(r'[^0-9A-Za-z_]', '_', plugin.name)}"
    spec = importlib.util.spec_from_file_location(module_name, plugin.render)
    if spec is None or spec.loader is None:
        raise RegistryError(f"cannot import renderer {plugin.render}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise RegistryError(f"plugin renderer {plugin.render} failed to import: {exc}") from exc
    render_fn = getattr(module, "render", None)
    if not callable(render_fn):
        raise RegistryError(f"{plugin.render} must define a callable render(waveform, sample_rate, params)")
    return module
