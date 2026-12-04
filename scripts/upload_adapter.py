"""Inspect unfamiliar files and propose a reviewed map to SCM input columns."""

import csv
import json
from pathlib import Path


FIELDS = ("date", "item", "store", "quantity", "price", "discount", "traffic", "path", "commodity", "stock", "remaining_shelf_life")
ALIASES = {
    "date": ("date", "dt", "day", "날짜", "일자", "판매일", "거래일", "timestamp"),
    "item": ("item", "item_id", "product", "product_id", "sku", "상품", "품목", "상품코드"),
    "store": ("store", "store_id", "shop", "매장", "점포"),
    "quantity": ("quantity", "qty", "unit_sales", "units", "sale_amount", "sales", "판매량", "수요", "수량"),
    "price": ("price", "unit_price", "shelf_price", "selling_price", "단가", "가격"),
    "discount": ("discount", "disc_rate", "discount_rate", "할인율"),
    "traffic": ("traffic", "visitors", "n_households", "방문객", "방문수"),
    "path": ("path", "category_path", "분류경로"),
    "commodity": ("commodity", "category", "department", "카테고리", "분류"),
    # Current stock (opening stock of that day, incl. today's arrival); the last date's value is used.
    "stock": ("stock", "inventory", "on_hand", "onhand", "stock_qty", "current_stock", "재고", "현재재고", "재고량", "재고수량"),
    "remaining_shelf_life": ("remaining_shelf_life", "remaining_life", "days_left", "남은유통기한", "잔여유통기한"),
}


def inspect_file(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        for encoding in ("utf-8-sig", "cp949"):
            try:
                with path.open(encoding=encoding, newline="") as handle:
                    reader = csv.DictReader(handle)
                    columns = reader.fieldnames or []
                    rows = [row for _, row in zip(range(5), reader)]
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("CSV 인코딩을 읽을 수 없습니다. UTF-8 또는 CP949로 저장해 주세요.")
    elif suffix == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        values = workbook.active.iter_rows(values_only=True)
        columns = [str(value or "") for value in next(values)]
        rows = [dict(zip(columns, row)) for _, row in zip(range(5), values)]
        workbook.close()
    elif suffix == ".parquet":
        import pyarrow.parquet as pq
        parquet = pq.ParquetFile(path)
        columns = parquet.schema_arrow.names
        rows = next(parquet.iter_batches(batch_size=5)).to_pylist()
    else:
        raise ValueError("CSV, XLSX, Parquet 파일만 지원합니다.")
    if not columns:
        raise ValueError("헤더가 비어 있습니다.")
    return columns, rows


def rule_map(columns):
    normalized = {column: "".join(char for char in column.lower() if char.isalnum()) for column in columns}
    result = {}
    used = set()
    for field, aliases in ALIASES.items():
        for alias in aliases:
            match = next((column for column, text in normalized.items() if text == "".join(char for char in alias.lower() if char.isalnum()) and column not in used), None)
            if match:
                result[field] = match
                used.add(match)
                break
    return result


def suggest(path: Path, call_solar=None):
    columns, rows = inspect_file(path)
    mapping = rule_map(columns)
    llm_used = False
    llm_error = None
    if call_solar:
        # Send headers and column types only. Raw customer values stay local.
        profile = {column: sorted({type(row.get(column)).__name__ for row in rows}) for column in columns}
        prompt = ("Return JSON with 'mapping' object from canonical fields " + ", ".join(FIELDS) +
                  " to exact original column names. Only map clear matches. Also return 'unit' as one of "
                  "quantity, normalized, revenue, unknown. Do not invent columns. "
                  "Headers and value types: " + json.dumps(profile, ensure_ascii=False))
        try:
            proposed = json.loads(call_solar([{"role": "system", "content": "You map retail table schemas. Respond with JSON only."},
                                              {"role": "user", "content": prompt}], json_mode=True))
            if isinstance(proposed.get("mapping"), dict):
                for field, column in proposed["mapping"].items():
                    if field in FIELDS and column in columns and column not in mapping.values():
                        mapping[field] = column
                llm_used = True
            unit = proposed.get("unit", "unknown")
        except Exception as exc:
            unit = "unknown"
            llm_error = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    else:
        unit = "unknown"
    quantity_col = mapping.get("quantity", "").lower()
    if "sale_amount" in quantity_col:
        unit = "normalized"
    elif any(token in quantity_col for token in ("revenue", "sales_value", "매출액")):
        unit = "revenue"
    elif quantity_col in ("quantity", "qty", "units", "unit_sales", "판매량", "수량"):
        unit = "quantity"
    return {"columns": columns, "sample": [{key: str(value)[:80] for key, value in row.items() if key in columns[:8]} for row in rows[:3]],
            "mapping": mapping, "unit": unit, "llmUsed": llm_used, "llmError": llm_error,
            "requiredMissing": [field for field in ("date", "item", "quantity") if field not in mapping]}
