"""YAML 설정 + 명령행 덮어쓰기(--set a.b=값) + ${paths.x} 치환."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import yaml

_REF = re.compile(r"\$\{([a-zA-Z0-9_.]+)\}")


def _get(cfg: dict, dotted: str) -> Any:
    cur: Any = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(f"설정 참조 ${{{dotted}}} 를 찾을 수 없습니다.")
        cur = cur[part]
    return cur


def _set(cfg: dict, dotted: str, value: Any) -> None:
    """리스트는 숫자 인덱스로: data.train.sources.0.args.max_hours=10"""
    parts = dotted.split(".")
    cur: Any = cfg
    for part in parts[:-1]:
        cur = cur[int(part)] if isinstance(cur, list) else cur.setdefault(part, {})
    if isinstance(cur, list):
        cur[int(parts[-1])] = value
    else:
        cur[parts[-1]] = value


def _resolve(node: Any, root: dict, depth: int = 0) -> Any:
    if depth > 10:
        raise ValueError("설정 치환이 너무 깊습니다 (순환 참조?)")
    if isinstance(node, dict):
        return {k: _resolve(v, root, depth) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve(v, root, depth) for v in node]
    if isinstance(node, str) and "${" in node:
        whole = _REF.fullmatch(node)
        if whole:
            return _resolve(_get(root, whole.group(1)), root, depth + 1)
        return _REF.sub(lambda m: str(_resolve(_get(root, m.group(1)), root, depth + 1)), node)
    return node


def load_config(path: str | Path, overrides: list[str] | None = None) -> dict[str, Any]:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    for item in overrides or []:
        key, sep, raw = item.partition("=")
        if not sep:
            raise ValueError(f"--set 형식은 key=value: {item!r}")
        _set(cfg, key.strip(), yaml.safe_load(raw))
    return _resolve(copy.deepcopy(cfg), cfg)
