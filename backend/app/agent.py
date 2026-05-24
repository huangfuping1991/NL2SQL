from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from .llm import LLMClient
from .tools import ToolBox


SYSTEM_PROMPT = """
你是一个用于学习的银行报表迁移 Agent。
你必须通过 JSON 回复，每次只能选择一个动作：
{
  "thought_summary": "给学习者看的简短判断摘要，不要输出隐藏推理",
  "next_action": "tool 或 final",
  "tool_name": "classify_task|get_metadata|validate_sql_safety|validate_fields|execute_sql|compare_results",
  "tool_args": {},
  "why_next": "为什么下一步要这么做",
  "final_answer": {}
}
原则：
1. LLM 负责规划、迁移、校验编排、纠错判断。
2. 工具负责事实、执行和安全边界。
3. 执行 SQL 前必须先做安全校验。
4. Data Agent 只能基于用户选择的当前表回答，不能硬编字段。
5. 如果工具结果显示字段缺失或执行失败，应修正或建议人工介入。
"""


class AgentRunner:
    def __init__(self) -> None:
        self.llm = LLMClient()
        self.tools = ToolBox()
        self.max_steps = int(os.getenv("AGENT_MAX_STEPS", "8"))

    def direct_llm(self, input_text: str) -> Dict[str, Any]:
        prompt = (
            "请直接把下面 Oracle DDL/SQL 转换成 GaussDB 集中式兼容写法。"
            "这个模式故意不提供工具校验，用于学习直接 LLM 调用的风险。\n\n"
            f"{input_text}"
        )
        output = self.llm.chat_text(
            [
                {"role": "system", "content": "你是数据库迁移助手。"},
                {"role": "user", "content": prompt},
            ]
        )
        return {
            "mode": "direct_llm",
            "output": output,
            "learning_note": "Direct LLM 没有元数据、执行反馈和硬性安全边界，因此可能生成看似合理但不可执行或口径错误的 SQL。",
        }

    def run_migration(self, input_text: str) -> Dict[str, Any]:
        user_payload = f"MIGRATION_AGENT\nTASK_TEXT:{input_text}"
        return self._run(user_payload)

    def run_data_agent(self, question: str, selected_table: Dict[str, str]) -> Dict[str, Any]:
        user_payload = json.dumps(
            {
                "mode": "DATA_AGENT",
                "task_text": question,
                "selected_table": selected_table,
            },
            ensure_ascii=False,
        )
        return self._run(user_payload)

    def _run(self, user_payload: str) -> Dict[str, Any]:
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_payload},
        ]
        trace: List[Dict[str, Any]] = []

        for step in range(1, self.max_steps + 1):
            decision = self.llm.chat_json(messages)
            trace_item: Dict[str, Any] = {
                "step": step,
                "thought_summary": decision.get("thought_summary", ""),
                "next_action": decision.get("next_action", ""),
                "tool_name": decision.get("tool_name"),
                "tool_args": decision.get("tool_args", {}),
                "why_next": decision.get("why_next", ""),
            }

            if decision.get("next_action") == "final":
                trace_item["final_answer"] = decision.get("final_answer", {})
                trace.append(trace_item)
                return {"trace": trace, "final_answer": decision.get("final_answer", {})}

            if decision.get("next_action") != "tool":
                trace_item["tool_result"] = {"ok": False, "error": "LLM 返回了未知动作。"}
                trace.append(trace_item)
                return {"trace": trace, "final_answer": {"status": "failed", "message": "LLM 返回了未知动作。"}}

            result = self._call_tool(decision.get("tool_name", ""), decision.get("tool_args", {}))
            trace_item["tool_result"] = result
            trace.append(trace_item)
            messages.append({"role": "assistant", "content": json.dumps(decision, ensure_ascii=False)})
            messages.append({"role": "user", "content": f"TOOL_RESULT:{json.dumps(result, ensure_ascii=False)}"})

        return {
            "trace": trace,
            "final_answer": {
                "status": "need_human_review",
                "message": f"Agent 达到最大轮次 {self.max_steps}，建议人工介入。",
            },
        }

    def _call_tool(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        if name == "classify_task":
            return self.tools.classify_task(args.get("text", "")).to_dict()
        if name == "get_metadata":
            return self.tools.get_metadata(
                system=args.get("system"),
                schema=args.get("schema"),
                table=args.get("table"),
                object_name=args.get("object_name"),
            ).to_dict()
        if name == "validate_sql_safety":
            return self.tools.validate_sql_safety(args.get("sql", ""), args.get("allowed_tables")).to_dict()
        if name == "validate_fields":
            return self.tools.validate_fields(args.get("sql", ""), args.get("allowed_tables")).to_dict()
        if name == "execute_sql":
            return self.tools.execute_sql(args.get("sql", "")).to_dict()
        if name == "compare_results":
            return self.tools.compare_results(args.get("source_sql", ""), args.get("target_sql", "")).to_dict()
        return {"ok": False, "error": f"未知工具: {name}"}
