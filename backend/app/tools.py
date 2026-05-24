from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .sample_data import CATALOG, SAMPLE_OBJECTS, create_connection, flatten_tables, rows_to_dicts


@dataclass
class ToolResult:
    ok: bool
    data: Any = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, "data": self.data, "error": self.error}


class ToolBox:
    def __init__(self) -> None:
        self.tables = flatten_tables()

    def list_catalog(self) -> Dict[str, Any]:
        return CATALOG

    def classify_task(self, text: str) -> ToolResult:
        lowered = text.lower()
        if re.search(r"\bcreate\s+(or\s+replace\s+)?procedure\b", lowered):
            task = "procedure_governance"
        elif re.search(r"\bcreate\s+table\b", lowered):
            task = "ddl_migration"
        elif re.search(r"\bselect\b", lowered):
            task = "sql_migration"
        else:
            task = "data_question"
        return ToolResult(True, {"task": task, "reason": "根据输入中的 SQL 关键词做初步分类，最终迁移和编排由 LLM 决定。"})

    def get_metadata(
        self,
        system: Optional[str] = None,
        schema: Optional[str] = None,
        table: Optional[str] = None,
        object_name: Optional[str] = None,
    ) -> ToolResult:
        if object_name and object_name in SAMPLE_OBJECTS:
            return ToolResult(True, SAMPLE_OBJECTS[object_name])
        if table:
            metadata = self.tables.get(table)
            if not metadata:
                return ToolResult(False, error=f"未找到表或对象: {table}")
            if system and metadata["system"] != system:
                return ToolResult(False, error=f"{table} 不属于系统 {system}")
            if schema and metadata["schema"] != schema:
                return ToolResult(False, error=f"{table} 不属于 schema {schema}")
            return ToolResult(True, metadata)
        return ToolResult(True, {"catalog": CATALOG, "objects": SAMPLE_OBJECTS})

    def validate_sql_safety(self, sql: str, allowed_tables: Optional[List[str]] = None) -> ToolResult:
        compact = re.sub(r"\s+", " ", sql.strip().lower())
        if not compact.startswith("select") and not compact.startswith("with"):
            return ToolResult(False, error="只允许 SELECT / WITH 查询。")
        forbidden = ["insert ", "update ", "delete ", "drop ", "alter ", "truncate ", "merge ", "grant "]
        hit = [word.strip() for word in forbidden if word in compact]
        if hit:
            return ToolResult(False, error=f"检测到危险语句: {', '.join(hit)}")
        if allowed_tables:
            referenced = self._extract_tables(sql)
            illegal = [name for name in referenced if name not in allowed_tables and name not in SAMPLE_OBJECTS]
            if illegal:
                return ToolResult(False, error=f"SQL 引用了未授权表: {', '.join(illegal)}")
        return ToolResult(True, {"message": "SQL 通过只读安全校验。"})

    def validate_fields(self, sql: str, allowed_tables: Optional[List[str]] = None) -> ToolResult:
        referenced_tables = self._extract_tables(sql)
        if allowed_tables:
            referenced_tables = [table for table in referenced_tables if table in allowed_tables]
        if not referenced_tables and allowed_tables:
            referenced_tables = allowed_tables

        known_columns = set()
        for table in referenced_tables:
            metadata = self.tables.get(table)
            if metadata:
                known_columns.update(col["name"].lower() for col in metadata["columns"])

        if not known_columns:
            return ToolResult(False, error="无法识别 SQL 引用的本地样例表。")

        identifiers = self._extract_possible_columns(sql)
        ignored = set(self._extract_tables(sql)) | {"select", "from", "where", "and", "or", "as", "on", "join", "left", "right", "inner", "outer", "group", "by", "order", "sum", "count", "avg", "max", "min", "case", "when", "then", "else", "end", "with", "limit", "date"}
        unknown = sorted({item for item in identifiers if item not in known_columns and item not in ignored and not item.isdigit()})
        return ToolResult(True, {"known_columns": sorted(known_columns), "unknown_identifiers": unknown})

    def execute_sql(self, sql: str) -> ToolResult:
        safe = self.validate_sql_safety(sql)
        if not safe.ok:
            return safe
        try:
            conn = create_connection()
            rows = conn.execute(sql).fetchmany(100)
            result = rows_to_dicts(rows)
            return ToolResult(True, {"row_count": len(result), "rows": result})
        except Exception as exc:
            return ToolResult(False, error=str(exc))

    def compare_results(self, source_sql: str, target_sql: str) -> ToolResult:
        source = self.execute_sql(self._normalize_oracle_for_sqlite(source_sql))
        target = self.execute_sql(target_sql)
        if not source.ok or not target.ok:
            return ToolResult(False, {"source": source.to_dict(), "target": target.to_dict()}, "源 SQL 或目标 SQL 执行失败。")
        source_rows = source.data["rows"]
        target_rows = target.data["rows"]
        summary = {
            "source_row_count": len(source_rows),
            "target_row_count": len(target_rows),
            "row_count_match": len(source_rows) == len(target_rows),
            "source_sample": source_rows[:3],
            "target_sample": target_rows[:3],
        }
        return ToolResult(True, summary)

    def _normalize_oracle_for_sqlite(self, sql: str) -> str:
        normalized = re.sub(r"\bnvl\s*\(", "coalesce(", sql, flags=re.IGNORECASE)
        normalized = re.sub(r"\brownum\s*<=\s*(\d+)", r"1=1 limit \1", normalized, flags=re.IGNORECASE)
        return normalized

    def _extract_tables(self, sql: str) -> List[str]:
        names = re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", sql, flags=re.IGNORECASE)
        return list(dict.fromkeys(name.lower() for name in names))

    def _extract_possible_columns(self, sql: str) -> List[str]:
        cleaned = re.sub(r"'[^']*'", " ", sql)
        cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", cleaned)
        tokens = re.findall(r"\b[a-zA-Z_][\w]*\b", cleaned.lower())
        return list(dict.fromkeys(tokens))
