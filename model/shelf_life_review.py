"""Reviewable product-name aliases for the local shelf-life reference table.

Exact SUB_COMMODITY matches still use the conservative minimum in shelf_life.py.
Aliases only become active after a person approves a catalog entry. The LLM
may propose a catalog name, but it cannot provide or alter a shelf-life value.
"""

import json
import hashlib
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from shelf_life import SHEET, WORKBOOK, load_shelf_life, lookup


DEFAULT_APPROVALS = Path(__file__).resolve().parents[1] / "data/shelf_life_approvals.json"
SCOPES = {"demo", "upload"}
# Verified spelling variants of one workbook row (v5 writes BANNANA).
SPELLING_ALIASES = {"bannana": {"banana", "bananas"}}


def approval_path() -> Path:
    configured = os.environ.get("FRESHMATE_SHELF_LIFE_APPROVALS")
    return Path(configured).resolve() if configured else DEFAULT_APPROVALS


def normalize(name: str) -> str:
    return str(name).rsplit(" > ", 1)[-1].strip().casefold()


def workbook_fingerprint(path: Path = WORKBOOK) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def english_name(name: str, reference: dict[str, dict] | None = None) -> str:
    """Return a stable English display name without guessing a shelf life."""
    value = str(name).rsplit(" > ", 1)[-1].strip()
    if not re.search(r"[가-힣]", value):
        return value
    reference = reference if reference is not None else catalog()
    aliases = pd.read_excel(WORKBOOK, sheet_name="SUB 통합 매핑",
                            usecols=["COMMODITY", "원본 SUB_COMMODITY", "통합 SUB_COMMODITY"])
    matching = aliases.loc[aliases["통합 SUB_COMMODITY"].astype(str).str.strip().eq(value)]
    originals = sorted(set(matching["원본 SUB_COMMODITY"].dropna().astype(str).str.strip()))
    if len(originals) == 1:
        return originals[0]
    commodities = sorted(set(matching["COMMODITY"].dropna().astype(str).str.strip()))
    if len(commodities) == 1:
        return commodities[0]
    matches = [entry["name"] for entry in reference.values()
               if any(row.get("group") == value for row in entry["rows"])]
    if len(matches) == 1:
        return matches[0]
    return "UNMAPPED ITEM " + hashlib.sha256(value.encode("utf-8")).hexdigest()[:8].upper()


def catalog(path: Path = WORKBOOK) -> dict[str, dict]:
    table = pd.read_excel(path, sheet_name=SHEET,
                          usecols=["DEPARTMENT", "COMMODITY", "SUB_COMMODITY", "중분류", "유통기한(일)"])
    grouped: dict[str, dict] = {}
    for index, row in table.iterrows():
        name = str(row["SUB_COMMODITY"]).strip()
        key = normalize(name)
        if not key:
            continue
        raw = row["유통기한(일)"]
        if pd.isna(raw):
            continue
        value = float(raw)
        if not math.isfinite(value) or value < 1:
            raise ValueError(f"유통기한 값이 올바르지 않습니다: {name}")
        entry = grouped.setdefault(key, {"name": name, "rawDays": value, "rows": []})
        entry["rawDays"] = min(entry["rawDays"], value)
        entry["rows"].append({"excelRow": int(index) + 2,
                              "department": str(row["DEPARTMENT"]).strip(),
                              "commodity": str(row["COMMODITY"]).strip(),
                              "subcommodity": name,
                              "group": "" if pd.isna(row["중분류"]) else str(row["중분류"]).strip(),
                              "rawDays": value})
    return grouped


def load_approvals(path: Path | None = None) -> dict:
    target = path or approval_path()
    if not target.exists():
        return {"version": 1, "demo": {}, "upload": {}}
    data = json.loads(target.read_text(encoding="utf-8"))
    if data.get("version") != 1 or any(not isinstance(data.get(scope), dict) for scope in SCOPES):
        raise ValueError("저장된 유통기한 승인 파일 형식이 올바르지 않습니다.")
    return data


def _write_approvals(data: dict, path: Path | None = None) -> None:
    target = path or approval_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)


def approve(scope: str, item: str, target_name: str, reference: dict[str, dict],
            path: Path | None = None) -> dict:
    if scope not in SCOPES or not normalize(item) or len(item) > 200:
        raise ValueError("매핑 범위 또는 상품명이 올바르지 않습니다.")
    candidate = reference.get(normalize(target_name))
    if candidate is None:
        raise ValueError("유통기한 표에 있는 품목만 승인할 수 있습니다.")
    data = load_approvals(path)
    record = {"item": item.strip(), "target": candidate["name"],
              "confirmedRawDays": candidate["rawDays"],
              "workbookFingerprint": workbook_fingerprint(),
              "approvedAt": datetime.now(timezone.utc).isoformat()}
    data[scope][normalize(item)] = record
    _write_approvals(data, path)
    return record


def set_owner_days(scope: str, item: str, days: int, path: Path | None = None) -> dict:
    if scope != "upload" or not isinstance(item, str) or not 0 < len(item.strip()) <= 200:
        raise ValueError("업로드 상품명을 확인해 주세요.")
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 90:
        raise ValueError("유통기한은 1~90일의 정수로 입력해 주세요.")
    data = load_approvals(path)
    record = {"item": item.strip(), "ownerDays": days,
              "approvedAt": datetime.now(timezone.utc).isoformat()}
    data[scope][normalize(item)] = record
    _write_approvals(data, path)
    return record


def revoke(scope: str, item: str, path: Path | None = None) -> None:
    if scope not in SCOPES or not normalize(item):
        raise ValueError("매핑 범위 또는 상품명이 올바르지 않습니다.")
    data = load_approvals(path)
    data[scope].pop(normalize(item), None)
    _write_approvals(data, path)


def resolve(item: str, scope: str, reference: dict[str, dict] | None = None,
            approvals: dict | None = None,
            shelf_map: dict[str, tuple[float | None, int | None]] | None = None) -> tuple[float | None, int | None, str]:
    """Return raw days, whole days and audited source; never infer an alias."""
    if scope not in SCOPES:
        raise ValueError("Unknown shelf-life scope")
    shelf_map = shelf_map if shelf_map is not None else load_shelf_life()
    raw, whole = lookup(item, shelf_map)
    if whole is not None:
        return raw, whole, f"{WORKBOOK.name}:SUB_COMMODITY 최소 유통기한(일)"
    approvals = approvals if approvals is not None else load_approvals()
    record = approvals[scope].get(normalize(item))
    if not record:
        # The dunnhumby pilot calls this BANANAS; v5 spells it BANNANA (typo).
        # Only these exact spelling variants are treated as the same row;
        # every other uploaded name stays on the approval workflow.
        if normalize(item) in SPELLING_ALIASES["bannana"]:
            raw, whole = shelf_map.get("bannana", (None, None))
            if whole is not None:
                return raw, whole, f"{WORKBOOK.name}:verified_spelling_alias:BANNANA"
        return None, None, "missing"
    if scope == "upload" and isinstance(record.get("ownerDays"), int) and 1 <= record["ownerDays"] <= 90:
        days = record["ownerDays"]
        return float(days), days, "owner_entered_days"
    reference = reference if reference is not None else catalog()
    candidate = reference.get(normalize(record.get("target", "")))
    if (candidate is None or candidate["rawDays"] != record.get("confirmedRawDays")
            or record.get("workbookFingerprint") != workbook_fingerprint()):
        return None, None, "approved_mapping_needs_review"
    raw = float(candidate["rawDays"])
    return raw, math.floor(raw), f"approved_alias:{candidate['name']}"


def review_items(items: list[str], scope: str, reference: dict[str, dict] | None = None,
                 approvals: dict | None = None) -> list[dict]:
    reference = reference if reference is not None else catalog()
    approvals = approvals if approvals is not None else load_approvals()
    shelf_map = load_shelf_life()
    result = []
    for item in sorted(set(items)):
        raw, whole, source = resolve(item, scope, reference, approvals, shelf_map)
        status = "exact" if source.startswith("category_") else "approved" if source.startswith(("approved_alias:", "owner_entered_days")) else "missing"
        result.append({"item": item, "displayName": english_name(item, reference), "status": status, "rawDays": raw,
                       "wholeDays": whole, "source": source,
                       "target": source.split(":", 1)[1] if source.startswith("approved_alias:") else None})
    return result
