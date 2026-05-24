from __future__ import annotations

import sqlite3
from typing import Any, Dict, List


CATALOG: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = {
    "spdb_core": {
        "ods": {
            "ods_customer": {
                "description": "客户基础信息表，粒度为客户。",
                "primary_key": ["cust_id"],
                "partition_fields": [],
                "sensitive_fields": ["cert_no", "phone"],
                "columns": [
                    {"name": "cust_id", "type": "varchar", "comment": "客户号"},
                    {"name": "cust_name", "type": "varchar", "comment": "客户名称"},
                    {"name": "cust_type", "type": "varchar", "comment": "客户类型"},
                    {"name": "cert_no", "type": "varchar", "comment": "证件号码"},
                    {"name": "phone", "type": "varchar", "comment": "手机号"},
                    {"name": "open_date", "type": "date", "comment": "开户日期"},
                ],
            },
            "ods_account": {
                "description": "账户基础信息表，粒度为账户。",
                "primary_key": ["acct_id"],
                "partition_fields": [],
                "sensitive_fields": [],
                "columns": [
                    {"name": "acct_id", "type": "varchar", "comment": "账户号"},
                    {"name": "cust_id", "type": "varchar", "comment": "客户号"},
                    {"name": "acct_type", "type": "varchar", "comment": "账户类型"},
                    {"name": "balance", "type": "decimal", "comment": "账户余额"},
                    {"name": "status", "type": "varchar", "comment": "账户状态"},
                ],
            },
        },
        "dwd": {
            "dwd_trade_flow": {
                "description": "交易流水明细表，粒度为单笔交易。",
                "primary_key": ["trade_id"],
                "partition_fields": ["trade_date"],
                "sensitive_fields": [],
                "columns": [
                    {"name": "trade_id", "type": "varchar", "comment": "交易流水号"},
                    {"name": "acct_id", "type": "varchar", "comment": "账户号"},
                    {"name": "cust_id", "type": "varchar", "comment": "客户号"},
                    {"name": "trade_date", "type": "date", "comment": "交易日期"},
                    {"name": "trade_type", "type": "varchar", "comment": "交易类型"},
                    {"name": "amount", "type": "decimal", "comment": "交易金额"},
                ],
            },
            "dwd_loan_balance": {
                "description": "贷款余额日表，粒度为客户每日余额。",
                "primary_key": ["cust_id", "stat_date"],
                "partition_fields": ["stat_date"],
                "sensitive_fields": [],
                "columns": [
                    {"name": "cust_id", "type": "varchar", "comment": "客户号"},
                    {"name": "stat_date", "type": "date", "comment": "统计日期"},
                    {"name": "loan_balance", "type": "decimal", "comment": "贷款余额"},
                    {"name": "overdue_days", "type": "integer", "comment": "逾期天数"},
                ],
            },
        },
    }
}


SAMPLE_OBJECTS = {
    "v_active_account": {
        "type": "view",
        "ddl": "CREATE VIEW v_active_account AS SELECT acct_id, cust_id, balance FROM ods_account WHERE status = 'ACTIVE';",
        "governance_hint": "简单视图，可以展开为 CTE 后写入报表 SQL 数据集。",
    },
    "p_month_end_risk": {
        "type": "procedure",
        "ddl": "CREATE OR REPLACE PROCEDURE p_month_end_risk AS BEGIN /* dynamic sql, temp table, branches */ NULL; END;",
        "governance_hint": "复杂存储过程，建议人工评估后由上游落表，报表层查询结果表。",
    },
}


def create_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    seed(conn)
    return conn


def seed(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        create table ods_customer (
            cust_id text primary key,
            cust_name text,
            cust_type text,
            cert_no text,
            phone text,
            open_date text
        );

        create table ods_account (
            acct_id text primary key,
            cust_id text,
            acct_type text,
            balance real,
            status text
        );

        create table dwd_trade_flow (
            trade_id text primary key,
            acct_id text,
            cust_id text,
            trade_date text,
            trade_type text,
            amount real
        );

        create table dwd_loan_balance (
            cust_id text,
            stat_date text,
            loan_balance real,
            overdue_days integer,
            primary key (cust_id, stat_date)
        );

        create view v_active_account as
        select acct_id, cust_id, balance
        from ods_account
        where status = 'ACTIVE';
        """
    )
    conn.executemany(
        "insert into ods_customer values (?, ?, ?, ?, ?, ?)",
        [
            ("C001", "上海星河贸易有限公司", "CORP", "MASK001", "13800000001", "2023-01-10"),
            ("C002", "杭州青木科技有限公司", "CORP", "MASK002", "13800000002", "2023-03-18"),
            ("C003", "王明", "PERSON", "MASK003", "13800000003", "2022-11-08"),
        ],
    )
    conn.executemany(
        "insert into ods_account values (?, ?, ?, ?, ?)",
        [
            ("A001", "C001", "SETTLE", 120000.50, "ACTIVE"),
            ("A002", "C002", "SETTLE", 83000.00, "ACTIVE"),
            ("A003", "C003", "SAVING", 15000.25, "FROZEN"),
        ],
    )
    conn.executemany(
        "insert into dwd_trade_flow values (?, ?, ?, ?, ?, ?)",
        [
            ("T001", "A001", "C001", "2026-05-01", "IN", 50000.00),
            ("T002", "A001", "C001", "2026-05-03", "OUT", 12000.00),
            ("T003", "A002", "C002", "2026-05-07", "IN", 30000.00),
            ("T004", "A003", "C003", "2026-05-08", "OUT", 2000.00),
        ],
    )
    conn.executemany(
        "insert into dwd_loan_balance values (?, ?, ?, ?)",
        [
            ("C001", "2026-05-31", 700000.00, 0),
            ("C002", "2026-05-31", 350000.00, 3),
            ("C003", "2026-05-31", 120000.00, 0),
        ],
    )
    conn.commit()


def flatten_tables() -> Dict[str, Dict[str, Any]]:
    tables: Dict[str, Dict[str, Any]] = {}
    for system, schemas in CATALOG.items():
        for schema, table_map in schemas.items():
            for table, metadata in table_map.items():
                tables[table] = {"system": system, "schema": schema, "table": table, **metadata}
    return tables


def rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(row) for row in rows]
