"""
端到端验证：用户只报食物名时，LLM 会不会按新 prompt 估算热量并写进 log_diet 参数。
真实 DB + 真实 Kimi，不经过 HTTP。

运行（backend/ 下，用 venv）：
    PYTHONPATH=. .venv/bin/python tests/e2e_log_diet_estimate.py

观察点：
  1. log_diet 被命中
  2. tool_start 的 arguments 里 calories_kcal / 蛋白碳水脂肪 是否为估算值（非零）
  3. 工具落库成功
  4. 最终回复是否标注"估算"
"""
import asyncio
import logging

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

from app.agent.loop import run_agent_stream
from app.agent.tools.base import AgentContext
from app.db.session import AsyncSessionLocal
from app.models.user import User

# 只报食物名，不报任何热量/营养 —— 这是触发问题的原始场景
USER_MSG = "帮我记录饮食：早上喝了一杯豆浆，吃了两个鸡蛋"


async def main():
    async with AsyncSessionLocal() as db:
        user = await db.get(User, 2)
        if user is None:
            raise SystemExit("user id=2 不存在，请先建测试用户")
        ctx = AgentContext(db=db, current_user=user)

        tool_called = False
        args_seen = None
        result_seen = None
        final_reply = ""

        async for ev in run_agent_stream(USER_MSG, ctx):
            t = ev["type"]
            if t == "tool_start" and ev["name"] == "log_diet":
                tool_called = True
                args_seen = ev["arguments"]
                print(f"[TOOL START] log_diet arguments={ev['arguments']}", flush=True)
            elif t == "tool_result" and ev["name"] == "log_diet":
                result_seen = ev["result"]
                print(f"[TOOL RESULT] {ev['result']}", flush=True)
            elif t == "done":
                final_reply = ev["reply"]

        print("\n== 结论 ==")
        print("log_diet 被调用:", tool_called)
        if args_seen:
            print("  参数 calories_kcal:", args_seen.get("calories_kcal"))
            print("  参数 protein_g:", args_seen.get("protein_g"))
            print("  参数 carbs_g:", args_seen.get("carbs_g"))
            print("  参数 fat_g:", args_seen.get("fat_g"))
            filled = all(args_seen.get(k) not in (None, "", 0) for k in
                         ("calories_kcal", "protein_g", "carbs_g", "fat_g"))
            print("  四个营养字段全部填充:", filled)
        if result_seen:
            print("  落库 calories_kcal:", result_seen.get("calories_kcal"))
        print("  回复标注估算:", "估算" in final_reply)
        print("  最终回复:", final_reply[:200])


asyncio.run(main())
