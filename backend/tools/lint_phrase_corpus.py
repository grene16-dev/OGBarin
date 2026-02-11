from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_ROLES = {"barkeep", "vendor"}
REQUIRED_KEYS = {"role_id", "intent", "text", "tags", "weight"}

FORBIDDEN_BY_ROLE = {
    "vendor": [
        "the room",
        "silence",
        "pattern",
        "motive",
        "the night brought",
        "door closed; now we're both committed",
    ],
    "barkeep": [
        "invoice",
        "deposit",
        "lead time",
        "unit price",
        "quote expires",
        "minimum order",
        "collateral",
    ],
}


def _is_list_of_str(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def lint_phrase_corpus(path: str) -> list[str]:
    errors: list[str] = []
    seen: dict[tuple[str, str, str], int] = {}
    corpus_path = Path(path)
    if not corpus_path.exists():
        return [f"File not found: {path}"]

    for lineno, raw in enumerate(corpus_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {lineno}: invalid json: {exc.msg}")
            continue
        if not isinstance(obj, dict):
            errors.append(f"line {lineno}: expected json object")
            continue

        missing = REQUIRED_KEYS - set(obj.keys())
        if missing:
            errors.append(f"line {lineno}: missing keys: {sorted(missing)}")
            continue

        role_id = obj.get("role_id")
        intent = obj.get("intent")
        text = obj.get("text")
        tags = obj.get("tags")
        weight = obj.get("weight")

        if role_id not in ALLOWED_ROLES:
            errors.append(f"line {lineno}: invalid role_id: {role_id!r}")
        if not isinstance(intent, str) or not intent.strip():
            errors.append(f"line {lineno}: intent must be non-empty string")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"line {lineno}: text must be non-empty string")
        elif len(text) > 120:
            errors.append(f"line {lineno}: text too long ({len(text)} > 120)")

        if not _is_list_of_str(tags):
            errors.append(f"line {lineno}: tags must be list[str]")
        elif len(tags) == 0:
            print(f"warning line {lineno}: tags is empty", file=sys.stderr)

        if not isinstance(weight, (int, float)):
            errors.append(f"line {lineno}: weight must be numeric")

        if isinstance(role_id, str) and isinstance(intent, str) and isinstance(text, str):
            key = (role_id, intent, text)
            if key in seen:
                errors.append(
                    f"line {lineno}: duplicate (role_id,intent,text), first seen at line {seen[key]}"
                )
            else:
                seen[key] = lineno

        if isinstance(role_id, str) and isinstance(text, str):
            text_low = text.lower()
            for needle in FORBIDDEN_BY_ROLE.get(role_id, []):
                if needle in text_low:
                    errors.append(
                        f"line {lineno}: forbidden substring for role '{role_id}': {needle!r} in text={text!r}"
                    )

    return errors


def _default_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "phrase_corpus.jsonl"


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else _default_path()
    errs = lint_phrase_corpus(str(target))
    if errs:
        for err in errs:
            print(err)
        return 1
    print(f"OK: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

