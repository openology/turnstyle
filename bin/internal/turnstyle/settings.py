"""The settings check: composes Claude Code settings from overlays and diffs them.

Claude Code reads and rewrites ``~/.claude/settings.json`` itself, so that file
cannot be generated without losing Claude Code's own writes.  Instead it is a
symlink to an untracked file, ``state/settings/claude-settings.json``, which
only the user edits by hand.  This module checks that file against the tracked
settings subsets ("overlays") rather than producing it:

a. read the live ``claude-settings.json``;
b. canonicalize it to ``canonical-claude-settings.json``;
c. overlay this repository's ``claude/settings.json`` on it, giving
   ``generated-claude-settings.json``;
d. overlay each user overlay's ``settings.json`` on that, in order;
e. canonicalize the result to ``user-generated-claude-settings.json``;
f. diff (e) against (b).

A difference means the live file lacks or contradicts something an overlay
asks for.  The check reports it loudly and, when run interactively, offers to
change the overlay that produced each difference so that it agrees with the
live file.  It never writes ``claude-settings.json``.

Merge rules (``merge``): objects merge key by key, recursively; an array gains
each overlay element it does not already contain, compared as JSON values, in
the overlay's order; any other value is replaced by the overlay's.  An overlay
therefore cannot remove anything -- it states a subset the live file must hold.
"""

from __future__ import annotations

import copy
import difflib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

LIVE = 'claude-settings.json'
CANONICAL = 'canonical-claude-settings.json'
GENERATED = 'generated-claude-settings.json'
USER_GENERATED = 'user-generated-claude-settings.json'

JsonPath = tuple[str | int, ...]


class SettingsError(Exception):
    """A settings file is missing, unreadable, or not a JSON object."""


def canonical_text(obj: Any) -> str:
    """Returns the one fixed written form: keys sorted, two-space indent."""
    return json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + '\n'


def load(path: Path) -> dict[str, Any]:
    """Reads a JSON object from ``path``, rejecting duplicate keys."""

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [k for k, _ in pairs]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise SettingsError(f'{path}: duplicate keys {dupes}')
        return dict(pairs)

    try:
        obj = json.loads(
            path.read_text(encoding='utf-8'), object_pairs_hook=no_duplicates
        )
    except FileNotFoundError as err:
        raise SettingsError(f'{path}: not found') from err
    except json.JSONDecodeError as err:
        raise SettingsError(f'{path}: invalid JSON: {err}') from err
    if not isinstance(obj, dict):
        raise SettingsError(f'{path}: not a JSON object')
    return obj


def merge(base: Any, overlay: Any) -> Any:
    """Returns ``overlay`` applied to ``base`` under the module's merge rules."""
    if isinstance(base, dict) and isinstance(overlay, dict):
        result = dict(base)
        for key, value in overlay.items():
            result[key] = (
                merge(base[key], value) if key in base else copy.deepcopy(value)
            )
        return result
    if isinstance(base, list) and isinstance(overlay, list):
        result = list(base)
        for item in overlay:
            if item not in result:
                result.append(copy.deepcopy(item))
        return result
    return copy.deepcopy(overlay)


@dataclass
class Layer:
    """One overlay: a name for messages and the settings file it comes from."""

    name: str
    path: Path


@dataclass
class Difference:
    """One place where an overlay asks for something the live file lacks.

    ``path`` locates the value; ``wanted`` is what the overlay supplies and
    ``live`` what the live file holds there (``MISSING`` when it holds nothing).
    For an array, ``wanted`` is a single element the live array lacks.
    """

    layer: Layer
    path: JsonPath
    wanted: Any
    live: Any
    in_array: bool = False


MISSING = object()


def _at(obj: Any, path: JsonPath) -> Any:
    for part in path:
        if isinstance(obj, dict) and part in obj:
            obj = obj[part]
        else:
            return MISSING
    return obj


def differences(
    live: Any, overlay: Any, layer: Layer, path: JsonPath = ()
) -> list[Difference]:
    """Lists what applying ``overlay`` to ``live`` would change."""
    found: list[Difference] = []
    if isinstance(overlay, dict):
        for key, value in overlay.items():
            sub = _at(live, (key,)) if isinstance(live, dict) else MISSING
            if sub is MISSING:
                found.append(Difference(layer, (*path, key), value, MISSING))
            else:
                found.extend(differences(sub, value, layer, (*path, key)))
    elif isinstance(overlay, list) and isinstance(live, list):
        for item in overlay:
            if item not in live:
                found.append(Difference(layer, path, item, live, in_array=True))
    elif overlay != live:
        found.append(Difference(layer, path, overlay, live))
    return found


@dataclass
class Result:
    """What one run of the check produced."""

    state_dir: Path
    diff: list[str]
    found: list[Difference] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.diff


def run(state_dir: Path, base: Layer, users: list[Layer]) -> Result:
    """Runs steps a-f, writing the derived files into ``state_dir``."""
    live = load(state_dir / LIVE)
    (state_dir / CANONICAL).write_text(canonical_text(live), encoding='utf-8')

    found: list[Difference] = []
    current: Any = live
    for index, layer in enumerate([base, *users]):
        overlay = load(layer.path) if layer.path.is_file() else {}
        found.extend(differences(current, overlay, layer))
        current = merge(current, overlay)
        if index == 0:
            (state_dir / GENERATED).write_text(
                canonical_text(current), encoding='utf-8'
            )
    (state_dir / USER_GENERATED).write_text(canonical_text(current), encoding='utf-8')

    diff = list(
        difflib.unified_diff(
            canonical_text(live).splitlines(keepends=True),
            canonical_text(current).splitlines(keepends=True),
            fromfile=CANONICAL,
            tofile=USER_GENERATED,
        )
    )
    return Result(state_dir, diff, found)


def describe(diff: Difference) -> str:
    """One line naming a difference, for the interactive prompt."""
    where = '.'.join(str(p) for p in diff.path) or '(top level)'
    wanted = json.dumps(diff.wanted, ensure_ascii=False)
    if diff.in_array:
        return f'{diff.layer.name}: {where} has element {wanted}, which the live array lacks'
    if diff.live is MISSING:
        return f'{diff.layer.name}: {where} = {wanted}, which the live file lacks'
    live = json.dumps(diff.live, ensure_ascii=False)
    return f'{diff.layer.name}: {where} = {wanted}, but the live file has {live}'


def adopt_live(diff: Difference) -> None:
    """Changes the overlay that produced ``diff`` so that it agrees with live.

    A missing value or array element is removed from the overlay; a
    contradicting value is replaced by the live one.  Containers the removal
    empties are removed too.  The overlay is rewritten in canonical form.
    """
    overlay = load(diff.layer.path)
    parent: Any = overlay
    for part in diff.path[:-1]:
        parent = parent[part]
    key = diff.path[-1] if diff.path else None
    if diff.in_array:
        target = parent[key] if key is not None else parent
        target.remove(diff.wanted)
    elif diff.live is MISSING:
        del parent[key]
    else:
        parent[key] = copy.deepcopy(diff.live)
    _prune_empty(overlay)
    diff.layer.path.write_text(canonical_text(overlay), encoding='utf-8')


def _prune_empty(obj: Any) -> None:
    if isinstance(obj, dict):
        for key in list(obj):
            _prune_empty(obj[key])
            if obj[key] in ({}, []):
                del obj[key]
