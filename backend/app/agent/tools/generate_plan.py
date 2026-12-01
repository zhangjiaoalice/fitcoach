"""
工具：生成用户的训练 + 饮食摄入计划
分工：
- 画像数据从 ctx.current_user 读，不让 llm 传体重 （避免两份真相）
- 算数全委托给 app.core.plan_calculator
"""
from typing import Any

from app.agent.tools.base import Tool, AgentContext, register_tool
from app.services import profile_service
from app.core import plan_calculator as pc

async def _handler(arguments: dict, ctx: AgentContext) -> dict[str, Any]:
    """
    执行： 读画像 -> 调纯函数 -> 组装返回
    """
    profile = await profile_service.get_profile(ctx.db, ctx.current_user.id)
    if profile is None:
        return {"error": "用户画像不存在, 请先完善个人画像再生成计划"}

    # mode 只认 flat / matched，非法值回退到默认 flat
    mode = arguments.get("mode", pc.MODE_FLAT)
    if mode not in [pc.MODE_FLAT, pc.MODE_MATCHED]:
        mode = pc.MODE_FLAT

    # 训练频率： LLM 当次指定优先，否则用画像值
    strength_days = arguments.get("strength_days") or profile.training_days_per_week

    # Decimal 必须转float，否则和 MET/8800 相乘会类型报错
    current_kg = float(profile.current_weight_kg)
    target_kg = float(profile.target_weight_kg)


    # 频率 clamp 到 3/4/5，并记录是否被调整
    try:
        strength_days = int(strength_days)
    except (TypeError, ValueError):
        strength_days = 3

    adjusted = strength_days
    strength_days = min(5, max(3, strength_days))
    freq_adjusted_note = None
    if adjusted != strength_days:
        freq_adjusted_note = (
            f"你的训练频率 {adjusted} 被调整为 {strength_days} 天（本工具支持每周3-5次力量训练）"
        )


    # 纯函数调用： bmr -> 周排布 -> 缺口 -> 每日摄入
    bmr = pc.calc_bmr(profile.gender, profile.age, float(profile.height_cm), current_kg)
    weekly = pc.build_weekly_split(strength_days, current_kg)
    weekly_kcal = sum(d["estimated_kcal"] for d in weekly)

    try:
        result = pc.clamp_deficit(bmr, profile.gender, current_kg, target_kg, weekly_kcal, mode=mode)
    except ValueError as e:
        return {"error": f"无法生成安全计划: {e}"}

    plan = pc.allocate_daily_intake(weekly, result, current_kg, mode=mode)

    # 组装返回： LLM 可解释 + 前端可渲染
    safety_notice = None
    if profile.health_notes:
        safety_notice = (
            f"⚠️用户有健康备注：{profile.health_notes}。"
            "给出任何饮食/训练建议前必须参考这些限制。"
        )

    # 延长周期的说明，讲给用户听
    extended_note = None
    if result.extended:
        extended_note = (
            f"按安全热量缺口计算，达成目标约需要 {result.plan_days} 天"
            f"（约 {result.plan_days // 7} 周），比 90 天长，这是为了保证摄入不低于健康下限。"
        )

    # 字段映射： 纯函数的 estimated_kcal -> 前端的 est_kcal
    weekly_out = []
    for d in plan:
        weekly_out.append({
            "day": d["day"],
            "type": d["type"],
            "title": d["title"],
            "tag": d["tag"],
            "duration_min": d["duration_min"],
            "est_kcal": d["estimated_kcal"],
            "daily_intake_kcal": d["daily_intake_kcal"],
            "protein_g": d["protein_g"],
            "exercises": d["exercises"]
        })


    return {
        "_safety_notice": safety_notice,
        "mode": mode,
        "bmr": round(bmr),
        "intake_baseline": round(result.intake_baseline),
        "daily_deficit": round(result.daily_deficit),
        "plan_days": result.plan_days,
        "extended": result.extended,
        "extended_reason": extended_note,
        "freq_adjusted_reason": freq_adjusted_note,
        "weekly": weekly_out,
    }


# 注册工具
generate_plan = Tool(
    name="generate_plan",
    description=(
        "生成用户的个性化训练与饮食摄入计划（推拉蹲三分化 + 有氧，含每日可摄入热量、"
        "蛋白质、单次消耗估算，并预测达成减重目标所需周期）。"
        "当用户要求'制定训练计划/减脂计划''每周怎么练''每天吃多少''多久能减到目标'时调用。"
        "画像数据自动从当前用户读取，无需用户提供身高体重。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": [pc.MODE_FLAT, pc.MODE_MATCHED],
                "description": "默认 flat（每天固定摄入、周期短）；matched 为精细化方案（训练日多吃、周期更长）。用户没明确要求时不要传。",
            },
            "strength_days": {
                "type": "integer",
                "minimum": 3,
                "maximum": 5,
                "description": "每周力量训练天数（3/4/5，不含有氧）。仅在用户当次对话明确指定频率时才传，否则用画像值。",
            },
        },
        "required": [],
    },
    handler=_handler
)

# 关键：import 本模块时把工具塞进全局 TOOL_REGISTRY。
# 少了这一行，__init__.py 里 import 了也没用——Loop 看不到这个工具。
register_tool(generate_plan)