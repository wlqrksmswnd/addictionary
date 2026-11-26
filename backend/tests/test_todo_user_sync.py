"""코드에 TODO(USER) 로 표시한 설정값·기준값이 docs/todo_user.md 에 빠짐없이 있는지 확인한다.

- app/core/config.py: TODO(USER) 가 붙은 줄의 필드, 그리고 TODO(USER) 주석 바로 아래에 이어지는 필드들
  (빈 줄이 나오면 그 묶음이 끝난 것으로 본다)
- configs/thresholds.yaml: TODO(USER) 가 붙은 키
- 그 밖의 코드 TODO(USER): 파일 경로가 문서에 언급돼 있어야 한다
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "todo_user.md").read_text(encoding="utf-8")


def config_todo_fields() -> set[str]:
    """TODO(USER) 가 붙은 줄의 필드 + TODO(USER) 주석 바로 아래에 붙어 이어지는 필드들.

    묶음 규칙: TODO 주석 뒤의 이어지는 주석(들여쓴 줄)과 구분선(# ---)은 묶음에 포함. 그 밖의 설명 주석이나
    빈 줄이 나오면 묶음이 끝난다 (필드 사이에 다른 설명 주석이 끼면 그 아래 필드는 대상이 아니다).
    """
    fields, active = set(), False
    for line in (ROOT / "app" / "core" / "config.py").read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        field = re.match(r"^\s{4}([A-Z][A-Z0-9_]+)\s*:", line)
        if not stripped:
            active = False
        elif "TODO(USER)" in line:
            if field:
                fields.add(field.group(1))
            else:
                active = True
        elif stripped.startswith("#"):
            continuation = stripped.startswith("# ---") or re.match(r"^#\s{2,}", stripped)
            if not continuation:
                active = False
        elif field and active:
            fields.add(field.group(1))
    return fields


def test_config_todo_fields_are_listed():
    fields = config_todo_fields()
    assert len(fields) > 20  # 파서가 제대로 동작하는지
    missing = sorted(f for f in fields if f"`{f}`" not in DOC)
    assert not missing, f"docs/todo_user.md 에 없는 TODO(USER) 설정값: {missing}"


def test_thresholds_yaml_todo_keys_are_listed():
    keys = re.findall(r"^\s*([a-z_]+):\s*null\s*#\s*TODO\(USER\)",
                      (ROOT / "configs" / "thresholds.yaml").read_text(encoding="utf-8"), re.M)
    assert keys
    missing = [k for k in keys if k not in DOC]
    assert not missing, f"docs/todo_user.md 에 없는 thresholds.yaml 항목: {missing}"


def test_other_code_todos_point_to_documented_files():
    excluded = {"app/core/config.py"}  # 위에서 필드 단위로 확인
    for path in [*ROOT.joinpath("app").rglob("*.py"), ROOT / "data" / "corrections.json"]:
        rel = path.relative_to(ROOT).as_posix()
        if rel in excluded or "TODO(USER)" not in path.read_text(encoding="utf-8"):
            continue
        assert rel in DOC or path.name in DOC, f"{rel} 의 TODO(USER) 가 docs/todo_user.md 에 언급되지 않음"
