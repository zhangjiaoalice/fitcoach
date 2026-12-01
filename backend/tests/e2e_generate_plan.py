"""
端到端验证：generate_plan 能否被 Agent 真正调到。
脱离 HTTP，直接跑 run_agent_stream（真实 DB + 真实 Kimi LLM）。

运行（backend/ 下，用 venv）：
    .venv/bin/python tests/e2e_generate_plan.py

观察点：
  1. 工具注册表里有没有 generate_plan
  2. LLM 会不会发起 generate_plan 的 tool_call
  3. 工具返回的结构（mode/bmr/plan_days/_safety_notice/weekly）对不对
  4. 最终 reply 有没有把计划讲给用户
"""
import asyncio

from app.agent.loop import run_agent_stream
from app.agent.tools.base import AgentContext, TOOL_REGISTRY
from app.db.session import AsyncSessionLocal
from app.models.user import User

# 触发语：明确要求"制定减脂计划"，期望 LLM 调 generate_plan
USER_MSG = "根据我的画像帮我制定一份减脂计划，每天大概吃多少、一周怎么练、多久能减到目标"


async def main():
    print("== 1. 工具注册表 ==")
    print("   注册工具数:", len(TOOL_REGISTRY))
    print("   generate_plan 在册:", "generate_plan" in TOOL_REGISTRY)

    async with AsyncSessionLocal() as db:
        # user 2 有 health_notes，顺带验证安全提示注入
        user = await db.get(User, 2)
        if user is None:
            raise SystemExit("user id=2 不存在，请先建测试用户")
        ctx = AgentContext(db=db, current_user=user)

        print("\n== 2. Agent 流式事件 ==")
        tool_called = False
        tool_result = None
        final_reply = ""

        async for ev in run_agent_stream(USER_MSG, ctx):
            t = ev["type"]
            if t == "delta":
                final_reply += ev["content"]
                print(ev["content"], end="", flush=True)
            elif t == "tool_start":
                print(f"\n   [TOOL START] {ev['name']}({ev['arguments']})", flush=True)
                if ev["name"] == "generate_plan":
                    tool_called = True
            elif t == "tool_result":
                r = ev["result"]
                print(f"   [TOOL RESULT] {ev['name']} → keys={list(r.keys())}", flush=True)
                if ev["name"] == "generate_plan":
                    tool_result = r
            elif t == "done":
                final_reply = ev["reply"]
                print(f"\n   [DONE] iterations={ev['iterations']} "
                      f"tools={[c['name'] for c in ev['tool_calls']]}", flush=True)
            elif t == "error":
                print(f"\n   [ERROR] {ev['message']}", flush=True)

        print("\n== 3. 结论 ==")
        print("   generate_plan 被调用:", tool_called)
        if tool_result:
            print("   mode:", tool_result.get("mode"))
            print("   bmr:", tool_result.get("bmr"), "plan_days:", tool_result.get("plan_days"))
            print("   _safety_notice:", tool_result.get("_safety_notice"))
            weekly = tool_result.get("weekly") or []
            print("   weekly 天数:", len(weekly))
            if weekly:
                print("   weekly[0] 字段:", list(weekly[0].keys()))
        print("   最终回复长度:", len(final_reply), "字")


asyncio.run(main())
