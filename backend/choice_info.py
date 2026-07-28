"""Validation and persistence helpers for exam choice rules."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import HTTPException


MAX_CHOICE_INFO_BYTES = 64 * 1024
MAX_RULES = 50
MAX_QIDS_PER_LIST = 50
MAX_GROUPS = 20
QID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


def parse_choice_info(raw_value: str | None) -> dict[str, list[dict[str, Any]]]:
    """Parse untrusted multipart data into the supported choice-rule schema."""
    if not raw_value:
        return {"rules": []}
    if len(raw_value.encode("utf-8")) > MAX_CHOICE_INFO_BYTES:
        raise HTTPException(status_code=413, detail="Choice information is too large")
    try:
        value = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Choice information must be valid JSON") from exc
    if not isinstance(value, dict) or set(value) != {"rules"} or not isinstance(value["rules"], list):
        raise HTTPException(status_code=400, detail="Choice information must contain only a rules list")
    if len(value["rules"]) > MAX_RULES:
        raise HTTPException(status_code=400, detail=f"At most {MAX_RULES} choice rules are allowed")

    rules: list[dict[str, Any]] = []
    for rule in value["rules"]:
        if not isinstance(rule, dict):
            raise HTTPException(status_code=400, detail="Each choice rule must be an object")
        rule_type = rule.get("type")
        if rule_type == "pick_n":
            if set(rule) != {"type", "n", "from"}:
                raise HTTPException(status_code=400, detail="Pick-N rules have type, n, and from fields only")
            qids = _validate_qids(rule["from"], "Pick-N question IDs")
            n = rule["n"]
            if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(qids):
                raise HTTPException(status_code=400, detail="Pick-N count must be between 1 and the number of questions")
            rules.append({"type": "pick_n", "n": n, "from": qids})
            continue

        if rule_type != "or_groups" or set(rule) != {"type", "groups"} or not isinstance(rule["groups"], list):
            raise HTTPException(status_code=400, detail="Unsupported choice rule")
        groups = rule["groups"]
        if not 2 <= len(groups) <= MAX_GROUPS:
            raise HTTPException(status_code=400, detail="An OR-group rule needs between 2 and 20 groups")
        normalized_groups = []
        group_qids: set[str] = set()
        labels: set[str] = set()
        for group in groups:
            if not isinstance(group, dict) or set(group) != {"label", "qids"}:
                raise HTTPException(status_code=400, detail="Each group needs label and qids fields only")
            label = group["label"]
            if not isinstance(label, str) or not label.strip() or len(label.strip()) > 64:
                raise HTTPException(status_code=400, detail="Each group label must be 1 to 64 characters")
            label = label.strip()
            if label.casefold() in labels:
                raise HTTPException(status_code=400, detail="Group labels must be unique within a rule")
            labels.add(label.casefold())
            qids = _validate_qids(group["qids"], "Group question IDs")
            if group_qids.intersection(qids):
                raise HTTPException(status_code=400, detail="A question ID cannot appear in multiple OR groups")
            group_qids.update(qids)
            normalized_groups.append({"label": label, "qids": qids})
        rules.append({"type": "or_groups", "groups": normalized_groups})
    return {"rules": rules}


def save_choice_info(choice_info: dict[str, list[dict[str, Any]]], output_dir: Path) -> Path:
    """Write normalized choice data beside an upload's outputs."""
    path = output_dir / "choice_info.json"
    path.write_text(json.dumps(choice_info, indent=2) + "\n", encoding="utf-8")
    return path


def _validate_qids(value: Any, field_name: str) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_QIDS_PER_LIST:
        raise HTTPException(status_code=400, detail=f"{field_name} must contain 1 to {MAX_QIDS_PER_LIST} items")
    if not all(isinstance(qid, str) and QID_PATTERN.fullmatch(qid) for qid in value):
        raise HTTPException(status_code=400, detail="Question IDs may use letters, numbers, dots, hyphens, and underscores")
    if len(set(value)) != len(value):
        raise HTTPException(status_code=400, detail=f"{field_name} cannot contain duplicates")
    return value
