"""What a folder has attached, and the one attach and the one detach every command goes through.

A folder's `.claude/settings.local.json` holds up to three traces of a bindle: its marketplace and plugin (it's
on there), its lock rules (it's read-only there) and `autoMemoryDirectory` (it's the writable one). They are
read and changed here and nowhere else, so a case fixed here is fixed for attach, detach and doctor alike.
"""
import os
import re
from pathlib import Path, PureWindowsPath

from .core import (BindleError, claude, declared_bindles, directory_marketplaces, is_writable, load_bindle,
                   plugin_id, quote, read_json, real, ref, same_path, set_domain, set_lock, settings_path, write_json)

DEFAULT_MEMORY = "it uses Claude Code's default memory folder"


# ---------- reading a folder's settings ----------

def memory_target(settings):
    """Where a folder's memories go, as (kind, value):
    "default"    nothing is set: Claude Code's own folder (value None)
    "bindle"     a bindle attached there (value: the bindle), which is what makes it the writable one
    "elsewhere"  a folder that exists but is no attached bindle's (value: the path as written)
    "gone"       a folder that doesn't exist, such as a bindle that moved or a path from another OS (value: the path)
    """
    memory_dir = settings.get("autoMemoryDirectory")
    if not memory_dir:
        return "default", None
    for b in declared_bindles(settings):
        if is_writable(settings, b):
            return "bindle", b
    return ("elsewhere" if real(memory_dir).is_dir() else "gone"), memory_dir


def _windows_style(path):
    return bool(re.match(r"^[A-Za-z]:[\\/]", str(path)))


def _parent(path):
    """A path's parent, for a path that may be written in another OS's form."""
    return str(PureWindowsPath(str(path)).parent if _windows_style(path) else Path(str(path)).parent)


def _name(path):
    return (PureWindowsPath(str(path)) if _windows_style(path) else Path(str(path))).name


def is_memory_of(memory_dir, root):
    """Whether memory_dir is the `memory` folder of the bindle at root, when neither may exist any more."""
    return bool(memory_dir) and same_path(_parent(memory_dir), root) and _name(memory_dir) == "memory"


def looks_like_path(text):
    text = str(text)
    return (os.sep in text or text.startswith(("~", ".")) or _windows_style(text)
            or (Path(os.path.expanduser(text)) / "bindle.json").exists())


def _attachment(settings, market, path, bindle, memory_only=False):
    """One bindle's traces in a folder's settings. `bindle` is None when nothing is at `path` any more;
    `memory_only` when all that's left is the memory folder setting."""
    plugins = [k for k in settings.get("enabledPlugins", {}) if market and k.endswith(f"@{market}")]
    return {"market": market, "path": str(path), "bindle": bindle, "plugins": plugins, "memory_only": memory_only}


def find_attachment(settings, wanted):
    """What `wanted` (a name, a marketplace name or a path) refers to in a folder's settings, or None.
    That's a bindle attached there, one whose folder is gone (it moved, was deleted, or its path was written on
    another OS), or a memory folder left set with nothing else."""
    wanted = str(wanted)
    live = declared_bindles(settings)
    for b in live:
        if wanted in (b["name"], b["market"]):
            return _attachment(settings, b["market"], b["root"], b)

    memory_dir = settings.get("autoMemoryDirectory")
    kind, _ = memory_target(settings)
    on_disk = Path(os.path.expanduser(wanted))
    if looks_like_path(wanted) and on_disk.exists():
        if kind == "elsewhere" and real(wanted) == real(memory_dir):
            return _attachment(settings, None, _parent(memory_dir), None, memory_only=True)
        b = load_bindle(wanted)  # says so when the path isn't a bindle
        if str(b["root"]) in {str(d["root"]) for d in live}:
            return _attachment(settings, b["market"], b["root"], b)
        if is_writable(settings, b):  # its plugin was removed some other way; the memory setting stayed
            return _attachment(settings, None, b["root"], b, memory_only=True)
        return None

    for market, path in directory_marketplaces(settings):
        if not Path(path).exists() and (wanted in (market, market.removeprefix("bindle-")) or same_path(wanted, path)):
            return _attachment(settings, market, path, None)

    if kind in ("gone", "elsewhere"):
        root = _parent(memory_dir)
        if same_path(wanted, memory_dir) or same_path(wanted, root) or wanted == _name(root):
            return _attachment(settings, None, root, None, memory_only=True)
    return None


def owns_memory(settings, attachment):
    """Whether the folder's memory setting is this attachment's, so detaching it must clear the setting."""
    memory_dir, b = settings.get("autoMemoryDirectory"), attachment["bindle"]
    if not memory_dir:
        return False
    if attachment["memory_only"]:
        return True
    return is_writable(settings, b) if b is not None else is_memory_of(memory_dir, attachment["path"])


# ---------- changing them ----------

def check_attach(b, folder, writable):
    """Refuse an attach that can't go through, before anything changes. A folder has one writable bindle; a
    memory folder that no longer exists isn't one, so it doesn't block (attach replaces it and says so)."""
    settings = read_json(settings_path(folder))  # also fails on unreadable settings
    if not writable:
        return
    kind, value = memory_target(settings)
    if kind == "bindle" and value["root"] != b["root"]:
        current, undo = value["memory"], f"bindle detach {ref(value)} {quote(str(folder))}"
    elif kind == "elsewhere" and real(value) != real(b["memory"]):
        current, undo = value, f"bindle detach {quote(value)} {quote(str(folder))}"
    else:
        return
    raise BindleError(
        f"{folder} already writes memories to {current}. A folder has one writable bindle: "
        f"detach that one first (`{undo}`), or attach {b['name']} without --writable.")


def attach(b, folder, writable):
    """Turn a bindle on in a folder: marketplace, plugin, the lock or the memory folder, and the domain record.
    Returns whether it's the folder's writable bindle afterwards."""
    sp = settings_path(folder)
    settings = read_json(sp)
    # Add the marketplace, or add it again if it was declared at another path (the bindle moved after a
    # detach, which keeps the declaration); Claude Code then re-points it.
    declared = dict(directory_marketplaces(settings)).get(b["market"])
    if not declared or real(declared) != b["root"]:
        claude(folder, "plugin", "marketplace", "add", str(b["root"]), "--scope", "local")
    if not read_json(sp).get("enabledPlugins", {}).get(plugin_id(b)):
        claude(folder, "plugin", "install", plugin_id(b), "--scope", "local")

    settings = read_json(sp)  # claude rewrote it
    if writable:
        kind, old = memory_target(settings)
        if kind == "gone":
            print(f"note: {folder} was set to write memories to {old}, which doesn't exist; they now go to {b['name']}")
        settings["autoMemoryDirectory"] = str(b["memory"])
        b["memory"].mkdir(exist_ok=True)
    is_the_writable = is_writable(settings, b)
    # Read-only bindles are locked; the writable one must stay editable for memory writes.
    set_lock(settings, b["root"], locked=not is_the_writable)
    write_json(sp, settings)
    if is_the_writable:
        set_domain(folder, b["name"])

    print(f"{b['name']} is on in {folder}" + (", and writable" if is_the_writable else ", read-only (locked against Claude's file-editing tools)"))
    return is_the_writable


def detach(folder, attachment):
    """Take every trace of one attachment (from find_attachment) out of a folder's settings: its plugin, its
    memory folder setting and domain record when it was the writable one, and its lock."""
    sp = settings_path(folder)
    market, b, path = attachment["market"], attachment["bindle"], attachment["path"]
    gone = b is None
    enabled = read_json(sp).get("enabledPlugins", {})
    for pid in attachment["plugins"]:
        if gone:  # Claude Code may refuse to uninstall from a marketplace whose folder is gone; the entry goes below
            try:
                claude(folder, "plugin", "uninstall", pid, "--scope", "local")
            except BindleError:
                pass
        elif enabled.get(pid):
            claude(folder, "plugin", "uninstall", pid, "--scope", "local")

    settings = read_json(sp)  # claude rewrote it
    if gone and market:
        settings.get("extraKnownMarketplaces", {}).pop(market, None)
        for pid in [k for k in settings.get("enabledPlugins", {}) if k.endswith(f"@{market}")]:
            settings["enabledPlugins"].pop(pid)
    # A bindle that's still there keeps its marketplace declaration: removing one is machine-wide in Claude Code.
    memory_dir = settings.get("autoMemoryDirectory")
    was_writable = owns_memory(settings, attachment)
    if was_writable:
        del settings["autoMemoryDirectory"]
        set_domain(folder, None)
    if settings.get("permissions"):
        set_lock(settings, path, locked=False)
    write_json(sp, settings)

    if attachment["memory_only"]:
        print(f"{folder} no longer writes memories to {memory_dir}; {DEFAULT_MEMORY}.")
    elif gone:
        print(f"Removed {market} (nothing was left at {path}) from {folder}.")
    else:
        if was_writable:
            print(f"{folder} no longer writes memories to {b['name']}; {DEFAULT_MEMORY}.")
        print(f"{b['name']} is off in {folder}.")
