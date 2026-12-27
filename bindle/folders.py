"""What a folder has attached, and the one attach and the one detach every command goes through.

A folder's `.claude/settings.local.json` holds up to three traces of a bindle: its marketplace and plugin (it's
on there), its lock rules (it's read-only there) and `autoMemoryDirectory` (it's the writable one). They are
read and changed here and nowhere else, so a case fixed here is fixed for attach, detach and doctor alike.
"""
import os
from pathlib import Path, PureWindowsPath

from .core import (WINDOWS, BindleError, claude, declared_bindles, directory_marketplaces, is_writable, load_bindle,
                   plugin_id, quote, read_json, real, ref, same_path, set_domain, set_lock, settings_path, windows_style, write_json)

DEFAULT_MEMORY = "it uses Claude Code's default memory folder"


# ---------- reading a folder's settings ----------

def _foreign(path):
    """Whether a path is written for another operating system, so nothing here can say if it exists: a Windows
    path read on macOS or Linux (a folder shared with WSL, or copied across), or the reverse."""
    path = str(path)
    return path.startswith("/") and not path.startswith("//") if WINDOWS else windows_style(path)


def _resolve(memory_dir, folder):
    """A memory setting as a real path. A relative one is relative to the folder it's set in, not to wherever
    this command happens to run."""
    path = Path(os.path.expanduser(str(memory_dir)))
    return real(path if path.is_absolute() or folder is None else Path(folder) / path)


def memory_target(settings, folder=None):
    """Where a folder's memories go, as (kind, value):
    "default"    nothing is set: Claude Code's own folder (value None)
    "bindle"     a bindle attached there (value: the bindle), which is what makes it the writable one
    "elsewhere"  a folder that exists but is no attached bindle's (value: the path as written)
    "gone"       a folder that doesn't exist, such as a bindle that was deleted or moved (value: the path)
    "foreign"    a path written for another operating system, which can't be checked from here (value: the path)
    """
    memory_dir = settings.get("autoMemoryDirectory")
    if not memory_dir:
        return "default", None
    for b in declared_bindles(settings):
        if is_writable(settings, b):
            return "bindle", b
    if _foreign(memory_dir):
        return "foreign", memory_dir
    return ("elsewhere" if _resolve(memory_dir, folder).is_dir() else "gone"), memory_dir


def _parent(path):
    """A path's parent, for a path that may be written in another OS's form."""
    return str(PureWindowsPath(str(path)).parent if windows_style(path) else Path(str(path)).parent)


def _name(path):
    return (PureWindowsPath(str(path)) if windows_style(path) else Path(str(path))).name


def is_memory_of(memory_dir, root):
    """Whether memory_dir is the `memory` folder of the bindle at root, when neither may exist any more."""
    return bool(memory_dir) and same_path(_parent(memory_dir), root) and _name(memory_dir) == "memory"


def looks_like_path(text):
    text = str(text)
    return (os.sep in text or text.startswith(("~", ".")) or windows_style(text)
            or (Path(os.path.expanduser(text)) / "bindle.json").exists())


def _attachment(settings, market, path, bindle, memory_only=False, stale=False):
    """One bindle's traces in a folder's settings. `bindle` is None when nothing is at `path` any more;
    `memory_only` when all that's left is the memory folder setting; `stale` when the bindle at `path` was
    renamed in place, so the marketplace declared for it is no longer its own."""
    plugins = [k for k in settings.get("enabledPlugins", {}) if market and k.endswith(f"@{market}")]
    return {"market": market, "path": str(path), "bindle": bindle, "plugins": plugins,
            "memory_only": memory_only, "stale": stale}


def find_attachment(settings, wanted, folder=None):
    """What `wanted` (a name, a marketplace name or a path) refers to in a folder's settings, or None.
    That's a bindle attached there, one whose folder is gone (it moved, was deleted, or its path was written on
    another OS), one renamed in place, or a memory folder left set with nothing else.

    A memory folder that still exists is the person's own setting, so only its exact path names it; a leftover
    one that's gone also answers to its bindle's old path or folder name."""
    wanted = str(wanted)
    live = declared_bindles(settings)
    for b in live:
        if wanted in (b["name"], b["market"]):
            return _attachment(settings, b["market"], b["root"], b)

    memory_dir = settings.get("autoMemoryDirectory")
    kind, _ = memory_target(settings, folder)
    leftover = kind in ("gone", "foreign")
    if looks_like_path(wanted) and Path(os.path.expanduser(wanted)).exists():
        if kind == "elsewhere" and real(wanted) == _resolve(memory_dir, folder):
            return _attachment(settings, None, _parent(memory_dir), None, memory_only=True)
        try:
            b = load_bindle(wanted)  # says so when the path isn't a bindle
        except BindleError:
            if leftover and same_path(wanted, _parent(memory_dir)):  # the folder is still there; the bindle isn't
                return _attachment(settings, None, _parent(memory_dir), None, memory_only=True)
            raise
        if str(b["root"]) in {str(d["root"]) for d in live}:
            return _attachment(settings, b["market"], b["root"], b)
        for market, path in directory_marketplaces(settings):  # declared under the name it had before a rename
            if Path(path).exists() and real(path) == b["root"]:
                return _attachment(settings, market, b["root"], b, stale=True)
        if is_writable(settings, b):  # its plugin was removed some other way; the memory setting stayed
            return _attachment(settings, None, b["root"], b, memory_only=True)
        return None

    for market, path in directory_marketplaces(settings):
        if not Path(path).exists() and (wanted in (market, market.removeprefix("bindle-")) or same_path(wanted, path)):
            return _attachment(settings, market, path, None)

    if leftover:
        root = _parent(memory_dir)
        if same_path(wanted, memory_dir) or same_path(wanted, root) or (kind == "gone" and wanted == _name(root)):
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
    memory folder that no longer exists isn't one, so it doesn't block (attach replaces it and says so). One
    written for another operating system may be live there, so it does block."""
    settings = read_json(settings_path(folder))  # also fails on unreadable settings
    if not writable:
        return
    kind, value = memory_target(settings, folder)
    if kind == "foreign":
        raise BindleError(
            f"{folder} is set to write memories to {value}, a path from another operating system, which can't be "
            f"checked from here. If this folder is also used from there, that setting is live: leave it, and attach "
            f"{b['name']} without --writable. To replace it, run `bindle detach {quote(value)} {quote(str(folder))}` first.")
    if kind == "bindle" and value["root"] != b["root"]:
        current, undo = value["memory"], f"bindle detach {ref(value)} {quote(str(folder))}"
    elif kind == "elsewhere" and _resolve(value, folder) != real(b["memory"]):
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
        kind, old = memory_target(settings, folder)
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
    gone = b is None or attachment["stale"]  # either way the declaration points at nothing that is this bindle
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
    elif attachment["stale"]:
        print(f"Removed {market} (the bindle at {path} is now named {b['name']}) from {folder}.")
    elif gone:
        print(f"Removed {market} (nothing was left at {path}) from {folder}.")
    else:
        if was_writable:
            print(f"{folder} no longer writes memories to {b['name']}; {DEFAULT_MEMORY}.")
        print(f"{b['name']} is off in {folder}.")
