from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List


class LLMClient:
    def __init__(self) -> None:
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = os.getenv("OPENAI_MODEL", "mock-agent")
        self.use_mock = not self.api_key or self.model.lower().startswith("mock")

    def chat_json(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        if self.use_mock:
            return self._mock_json(messages)
        content = self._chat(messages, response_format={"type": "json_object"})
        return self._parse_json(content)

    def chat_text(self, messages: List[Dict[str, str]]) -> str:
        if self.use_mock:
            return self._mock_text(messages)
        return self._chat(messages)

    def _chat(self, messages: List[Dict[str, str]], response_format: Dict[str, str] | None = None) -> str:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
        }
        if response_format:
            payload["response_format"] = response_format
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=data,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"LLM HTTP {exc.code}: {detail}") from exc
        return body["choices"][0]["message"]["content"]

    def _parse_json(self, content: str) -> Dict[str, Any]:
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, flags=re.DOTALL)
            if match:
                return json.loads(match.group(0))
            raise

    def _mock_text(self, messages: List[Dict[str, str]]) -> str:
        user_text = messages[-1]["content"]
        if "create table" in user_text.lower():
            return (
                "CREATE TABLE gauss_demo_table (\n"
                "  id varchar(32) PRIMARY KEY,\n"
                "  amount numeric(18,2),\n"
                "  created_at timestamp\n"
                ");\n\n"
                "说明：这是 mock LLM 的直接迁移结果，用来观察 Direct LLM 缺少工具校验的问题。"
            )
        return (
            "SELECT cust_id, COALESCE(SUM(amount), 0) AS total_amount\n"
            "FROM dwd_trade_flow\n"
            "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01'\n"
            "GROUP BY cust_id\n"
            "LIMIT 10;\n\n"
            "说明：这是 mock LLM 的直接转换结果。真实模式下会调用 OpenAI-compatible 模型。"
        )

    def _mock_json(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        transcript = "\n".join(message["content"] for message in messages)
        last = messages[-1]["content"]
        is_data_agent = "DATA_AGENT" in transcript
        step_count = transcript.count("TOOL_RESULT")

        if step_count == 0:
            if is_data_agent:
                return {
                    "thought_summary": "先读取用户所选表的元数据，确认当前表是否能回答问题。",
                    "next_action": "tool",
                    "tool_name": "get_metadata",
                    "tool_args": self._extract_json_field(last, "selected_table", {"table": "dwd_trade_flow"}),
                    "why_next": "Data Agent 必须先受控选表，再让模型基于当前表字段生成 SQL。",
                }
            return {
                "thought_summary": "先判断输入属于 DDL 迁移、SQL 迁移还是治理问题。",
                "next_action": "tool",
                "tool_name": "classify_task",
                "tool_args": {"text": self._extract_task_text(transcript)},
                "why_next": "Agent 需要先确定任务类型，再决定后续工具链。",
            }

        if step_count == 1:
            if is_data_agent:
                question = self._extract_task_text(transcript).lower()
                if "贷款" in question or "loan" in question:
                    return {
                        "thought_summary": "当前表元数据中没有贷款余额字段，继续生成 SQL 会导致字段幻觉。",
                        "next_action": "final",
                        "final_answer": {
                            "status": "need_better_table",
                            "message": "当前表无法回答贷款余额问题，请选择 dwd_loan_balance。",
                            "sql": "",
                        },
                        "why_next": "银行问数场景宁愿拒绝，也不能硬编字段。",
                    }
                sql = (
                    "SELECT cust_id, SUM(amount) AS total_amount "
                    "FROM dwd_trade_flow "
                    "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01' "
                    "GROUP BY cust_id"
                )
                return {
                    "thought_summary": "所选交易流水表包含交易金额和交易日期，可以回答月度交易金额汇总。",
                    "next_action": "tool",
                    "tool_name": "validate_sql_safety",
                    "tool_args": {"sql": sql, "allowed_tables": ["dwd_trade_flow"]},
                    "why_next": "生成 SQL 后必须先做只读和授权表校验。",
                }
            return {
                "thought_summary": "已识别为 SQL/DDL 迁移任务，下一步查询相关样例元数据，降低字段幻觉。",
                "next_action": "tool",
                "tool_name": "get_metadata",
                "tool_args": {},
                "why_next": "迁移前先拿到字段和对象上下文。",
            }

        if step_count == 2:
            if is_data_agent:
                sql = (
                    "SELECT cust_id, SUM(amount) AS total_amount "
                    "FROM dwd_trade_flow "
                    "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01' "
                    "GROUP BY cust_id"
                )
                return {
                    "thought_summary": "SQL 通过安全校验，继续执行以验证可运行。",
                    "next_action": "tool",
                    "tool_name": "execute_sql",
                    "tool_args": {"sql": sql},
                    "why_next": "工具执行结果是事实反馈，不能只相信模型生成。",
                }
            sql = (
                "SELECT cust_id, SUM(amount) AS total_amount "
                "FROM dwd_trade_flow "
                "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01' "
                "GROUP BY cust_id"
            )
            return {
                "thought_summary": "根据元数据生成第一版 GaussDB 风格 SQL，先做字段校验。",
                "next_action": "tool",
                "tool_name": "validate_fields",
                "tool_args": {"sql": sql, "allowed_tables": ["dwd_trade_flow"]},
                "why_next": "字段校验能发现模型编造字段或表选错。",
            }

        if step_count == 3:
            if is_data_agent:
                return {
                    "thought_summary": "SQL 已执行成功，可以给出结果和业务口径解释。",
                    "next_action": "final",
                    "final_answer": {
                        "status": "success",
                        "sql": (
                            "SELECT cust_id, SUM(amount) AS total_amount "
                            "FROM dwd_trade_flow "
                            "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01' "
                            "GROUP BY cust_id"
                        ),
                        "explanation": "按客户号分组，汇总 2026 年 5 月交易流水表中的 amount 字段。",
                    },
                    "why_next": "执行结果证明 SQL 可以跑，最后补充口径解释。",
                }
            sql = (
                "SELECT cust_id, SUM(amount) AS total_amount "
                "FROM dwd_trade_flow "
                "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01' "
                "GROUP BY cust_id"
            )
            return {
                "thought_summary": "字段校验通过，继续做只读安全校验。",
                "next_action": "tool",
                "tool_name": "validate_sql_safety",
                "tool_args": {"sql": sql},
                "why_next": "任何执行前都必须经过硬性安全边界。",
            }

        if step_count == 4:
            sql = (
                "SELECT cust_id, SUM(amount) AS total_amount "
                "FROM dwd_trade_flow "
                "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01' "
                "GROUP BY cust_id"
            )
            return {
                "thought_summary": "安全校验通过，执行 SQL 看是否真正可运行。",
                "next_action": "tool",
                "tool_name": "execute_sql",
                "tool_args": {"sql": sql},
                "why_next": "试执行能暴露语法和运行期问题。",
            }

        return {
            "thought_summary": "工具执行成功，给出最终迁移结果和学习要点。",
            "next_action": "final",
            "final_answer": {
                "status": "success",
                "sql": (
                    "SELECT cust_id, SUM(amount) AS total_amount\n"
                    "FROM dwd_trade_flow\n"
                    "WHERE trade_date >= '2026-05-01' AND trade_date < '2026-06-01'\n"
                    "GROUP BY cust_id;"
                ),
                "learning_note": "Agent 没有一次性相信模型输出，而是通过元数据、字段校验、安全校验和试执行逐步收敛。",
            },
            "why_next": "达到可执行结果，结束循环。",
        }

    def _extract_task_text(self, text: str) -> str:
        match = re.search(r"TASK_TEXT:(.*)", text, flags=re.DOTALL)
        return match.group(1).strip() if match else text[-2000:]

    def _extract_json_field(self, text: str, field: str, default: Dict[str, Any]) -> Dict[str, Any]:
        try:
            payload = json.loads(text)
            value = payload.get(field, default)
            return value if isinstance(value, dict) else default
        except Exception:
            return default
