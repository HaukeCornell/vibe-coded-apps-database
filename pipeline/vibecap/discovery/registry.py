"""Registry of discovery adapters.

Adapters live in ``vibecap/discovery/<module>.py`` and are imported lazily, by
name, so a broken or missing adapter never prevents the rest of the pipeline
from running (adapters are written by different people at different times).

A module is either
  * a single adapter (module-level ``SOURCE``, ``CHANNEL``, ``DESCRIPTION``,
    ``discover``), or
  * a container of several adapters: module-level ``ADAPTERS`` = list of objects
    (or sub-modules / SimpleNamespaces) that each have those four attributes.

``SOURCES`` maps a *name* to an adapter object. Every adapter is registered
under its ``SOURCE`` string (e.g. ``gallery:lovable_launched``); single-adapter
modules are additionally registered under their module name (e.g. ``lovable``).
"""
from __future__ import annotations

import importlib
from collections.abc import Mapping
from typing import Any, Iterator

# Modules the integrator expects. Missing ones are tolerated (reported by
# `vibecap sources` as "missing").
MODULES: tuple[str, ...] = (
    # galleries / showcases
    "lovable", "bolt", "base44", "replit", "anything", "other_showcases_a",
    "v0", "websim", "rocket", "meku", "figma_make", "readdy", "other_showcases_b",
    "platforms_c", "community_d",
    # repositories, legacy seeds, comparison groups
    "github_readme", "legacy", "controls",
)

_cache: dict[str, Any] = {}           # module name -> module or Exception
_REQUIRED = ("SOURCE", "CHANNEL", "DESCRIPTION", "discover")


def _load(module_name: str):
    if module_name not in _cache:
        try:
            _cache[module_name] = importlib.import_module(f"vibecap.discovery.{module_name}")
        except Exception as e:          # missing file, syntax error, missing dep...
            _cache[module_name] = e
    return _cache[module_name]


def _is_adapter(obj) -> bool:
    return all(hasattr(obj, a) for a in _REQUIRED)


def adapters_of(module_name: str) -> list:
    """All adapter objects defined by a module ([] if missing/broken)."""
    mod = _load(module_name)
    if isinstance(mod, Exception):
        return []
    out = []
    if hasattr(mod, "ADAPTERS"):
        ads = getattr(mod, "ADAPTERS")
        if isinstance(ads, Mapping):          # {source: adapter} form (galleries_a)
            ads = list(ads.values())
        out.extend(a for a in ads if _is_adapter(a))
    elif _is_adapter(mod):
        out.append(mod)
    return out


def module_status() -> list[dict]:
    """One row per expected module: name, status (ok|missing|error|no_adapter), sources, error."""
    rows = []
    for m in MODULES:
        mod = _load(m)
        if isinstance(mod, ModuleNotFoundError) and mod.name == f"vibecap.discovery.{m}":
            rows.append({"module": m, "status": "missing", "sources": [], "error": None})
        elif isinstance(mod, Exception):
            rows.append({"module": m, "status": "error", "sources": [], "error": f"{type(mod).__name__}: {mod}"})
        else:
            ads = adapters_of(m)
            rows.append({"module": m, "status": "ok" if ads else "no_adapter",
                         "sources": [a.SOURCE for a in ads], "channels": [a.CHANNEL for a in ads],
                         "descriptions": [a.DESCRIPTION for a in ads], "error": None})
    return rows


def _build() -> dict[str, Any]:
    reg: dict[str, Any] = {}
    for m in MODULES:
        ads = adapters_of(m)
        if len(ads) == 1:
            reg.setdefault(m, ads[0])
        for a in ads:
            reg.setdefault(a.SOURCE, a)
    return reg


class _LazySources(Mapping):
    """name -> adapter, resolved on first access."""

    def __init__(self):
        self._reg: dict[str, Any] | None = None

    def _r(self) -> dict[str, Any]:
        if self._reg is None:
            self._reg = _build()
        return self._reg

    def __getitem__(self, k: str):
        return self._r()[k]

    def __iter__(self) -> Iterator[str]:
        return iter(self._r())

    def __len__(self) -> int:
        return len(self._r())

    def reload(self) -> None:
        _cache.clear()
        self._reg = None


SOURCES: Mapping[str, Any] = _LazySources()


def get(name: str):
    """Resolve a module name, a SOURCE string, or a module-name prefix like
    'lovable' for a multi-adapter module. Returns a list of adapters."""
    if name in SOURCES:
        return [SOURCES[name]]
    if name in MODULES:
        ads = adapters_of(name)
        if ads:
            return ads
    raise KeyError(name)


def all_adapters() -> list:
    """Every loadable adapter, each once, in MODULES order."""
    seen, out = set(), []
    for m in MODULES:
        for a in adapters_of(m):
            if a.SOURCE not in seen:
                seen.add(a.SOURCE)
                out.append(a)
    return out
