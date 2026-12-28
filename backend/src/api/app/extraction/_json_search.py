"""Tiny helpers for finding fields inside unpredictable JSON trees.

Platform payloads rename and re-nest fields frequently, so strategies that
look up values by walking fixed paths are the first thing to break on an
upstream change. These helpers accept a list of candidate key names and
traverse the whole tree, which survives a rename as long as *any* of the
historical names is still present.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any


def iter_values(tree: Any, keys: Iterable[str]) -> Iterator[Any]:
    """Yield every value found under any of ``keys``, anywhere in ``tree``."""

    wanted = set(keys)
    stack: list[Any] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key in wanted:
                    yield value
                if isinstance(value, (dict, list)):
                    stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)


def first_value(tree: Any, keys: Iterable[str]) -> Any | None:
    for value in iter_values(tree, keys):
        return value
    return None


def first_url(tree: Any, keys: Iterable[str]) -> str | None:
    """Like :func:`first_value` but only returns values that look like URLs."""

    for value in iter_values(tree, keys):
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            return value
        if isinstance(value, dict):
            inner = value.get("url")
            if isinstance(inner, str) and inner.startswith(("http://", "https://")):
                return inner
    return None
