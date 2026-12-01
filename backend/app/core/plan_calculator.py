"""
计划中心： 纯计算层
无 DB/LLM/IO
"""
from dataclasses import dataclass
from math import ceil

KCAL_PER_KG_FAT = 8800                                      # 每公斤脂肪需要消耗的热量，单位：kcal
MAX_DAILY_DEFICIT = 750                                     # 每日最大缺口，单位：kcal
GENDER_FLOOR = {"male": 1500, "female": 1200}               # 性别基线，男性1500，女性1200
PROTEIN_G_PER_KG = 1.6                                      # 每公斤体重需要摄入的蛋白质克数
DEFAULT_DAYS = 90                                           # 默认周期，90天
ACTIVITY_FACTOR = 1.2                                       # 久坐基线，刻意训练另算，防双算
MODE_FLAT = "flat"                                          # 默认模式：周期短、每天固定摄入，作为普通用户的默认展示方案
MODE_MATCHED = "matched"                                    # 精细化方案：训练日多吃，但 D 受 baseline-floor 约束，周期更长
MET = {"strength": 5.0, "brisk_walk": 4.3, "jog": 7.0}      # 运动类型对应的 MET 值


@dataclass(frozen=True)
class DeficitResult:
    training_burn: float     # 日均训练消耗
    dietary_deficit: float   # 饮食缺口
    daily_deficit: float     # 日均总缺口 D
    intake_baseline: float   # BMR × 1.2
    plan_days: int           # 延长后可能 > 90
    extended: bool           # 是否延长周期
    protein_g: float         # 每日蛋白质摄入量


def calc_bmr(gender, age, height_cm, weight_kg) -> float:
    """计算基础代谢"""
    if gender == "male":
        return 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    return 10 * weight_kg + 6.25 * height_cm - 5 * age - 161


def estimate_session_kcal(met_type, weight_kg, duration_min) -> float:
    """估算单次运动消耗热量 = MET x 体重kg x 时长h。"""
    return MET[met_type] * weight_kg * duration_min / 60


def clamp_deficit(bmr, gender, current_kg, target_kg, weekly_training_kcal,
                  mode=MODE_FLAT, plan_days=DEFAULT_DAYS) -> DeficitResult:
    """
    两条缺口线 + 延长周期。

    默认 MODE_FLAT：周期短、每天固定摄入，作为普通用户的默认展示方案。
    MODE_MATCHED 为可选精细化方案：训练日多吃，但 D 受 baseline-floor 约束，周期更长。
    两个模式各自算自己的周期，不能混用（matched 用 flat 的周期会破摄入下限）。

    参数:
      weekly_training_kcal: 一周训练总消耗（build_weekly_split 的 Σestimated_kcal）
      mode: flat / matched
      plan_days: 期望周期，默认 90 天
    """
    # 饮食基线：坐着不动维持体重该吃多少。刻意训练另算，避免和训练缺口双算。
    baseline = bmr * ACTIVITY_FACTOR
    # 摄入下限：既不能低于 BMR，也不能低于性别绝对下限（女 1200 / 男 1500）。
    floor = max(bmr, GENDER_FLOOR[gender])
    if floor >= baseline:
        # BMR 很低 / 性别下限很高时挖不出安全缺口，交给上层提示用户
        raise ValueError("摄入下限已不低于饮食基线，无法构造安全缺口")

    # 非减重目标（维持 / 增肌）：不套用减脂缺口模型，返回零缺口
    delta = current_kg - target_kg
    if delta <= 0:
        return DeficitResult(
            training_burn=0.0, dietary_deficit=0.0, daily_deficit=0.0,
            intake_baseline=baseline, plan_days=plan_days, extended=False,
            protein_g=PROTEIN_G_PER_KG * current_kg,
        )

    # 日均训练消耗：weekly_training_kcal 是【一周】总量，除以 7
    training_burn = weekly_training_kcal / 7
    # 想在 plan_days 内减到位，每天平均需要的缺口
    total = delta * KCAL_PER_KG_FAT
    need = total / plan_days

    # 训练缺口：优先用满已有训练消耗，但单日封顶
    training_gap = min(training_burn, MAX_DAILY_DEFICIT)
    # 安全上限 by mode:
    #   flat    每日固定摄入，缺口 = 训练 + 饮食，上限 = 750
    #   matched 休息日摄入最低 = baseline - D，必须 >= floor，故 D <= baseline - floor
    if mode == MODE_FLAT:
        max_D = min(MAX_DAILY_DEFICIT, training_gap + (baseline - floor))
    else:
        max_D = min(MAX_DAILY_DEFICIT, baseline - floor)

    # 够不着目标缺口 → 撞夹钳，D 只能取安全上限
    D = min(need, max_D)
    dietary_gap = max(0.0, D - training_gap)
    # D < need 才是"延长周期"；dietary_gap>0 只是常态（说明饮食也在贡献缺口）
    extended = D < need
    if extended:
        # 用真实可达成缺口 D 反推天数，再向上取整到整周
        plan_days = ceil(total / D / 7) * 7

    return DeficitResult(
        training_burn=training_burn,
        dietary_deficit=dietary_gap,
        daily_deficit=D,
        intake_baseline=baseline,
        plan_days=plan_days,
        extended=extended,
        protein_g=PROTEIN_G_PER_KG * current_kg,
    )


# ---------------------------------------------------------------------------
# 训练排布 + 每日摄入分配
# ---------------------------------------------------------------------------

# 一周七天的显示名，和前端 PlanView 的 day 字段一致。
_WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]

# 每种训练类型的展示信息。met 用于热量估算；exercises 是占位动作库，
# 后续可由 RAG 知识库或 LLM 个性化替换，不影响本层结构。
_TRAIN_META = {
    "push":   {"title": "推 · 胸肩三头", "tag": "力量", "met": "strength", "minutes": 45,
               "exercises": [("卧推", "4×8"), ("哑铃肩推", "3×10"), ("侧平举", "3×12"), ("绳索下压", "3×12")]},
    "pull":   {"title": "拉 · 背二头",   "tag": "力量", "met": "strength", "minutes": 45,
               "exercises": [("引体向上", "4×8"), ("杠铃划船", "3×10"), ("硬拉", "3×6"), ("哑铃弯举", "3×12")]},
    "squat":  {"title": "蹲 · 臀腿",     "tag": "力量", "met": "strength", "minutes": 50,
               "exercises": [("杠铃深蹲", "4×8"), ("腿举", "3×10"), ("臀桥", "3×12"), ("腿弯举", "3×12")]},
    "cardio": {"title": "有氧 · 快走 30min", "tag": "有氧", "met": "brisk_walk", "minutes": 30,
               "exercises": [("快走", "30min")]},
    "rest":   {"title": "休息 · 主动恢复", "tag": "休息", "met": None, "minutes": 0,
               "exercises": []},
}

# 三种频率的周模板：直接写死"哪天练什么"，比运行时搜索更可控、可测试。
# 约束（对应前面定的规则）：
#   - 力量日尽量隔开；5 天力量时相邻不可避免，但蹲（第 4 位）后面跟上肢 push，不接大重量下肢。
#   - 蹲每周只排 1 次，避免膝盖连轴。
#   - 每周至少留 1 天完全休息（rest）。
# 模板里的 cardio 个数是缺省值，可由 cardio_sessions 参数在合法范围内增减。
_WEEK_TEMPLATES = {
    3: ["push", "cardio", "pull", "cardio", "squat", "cardio", "rest"],
    4: ["push", "cardio", "pull", "rest", "squat", "cardio", "push"],
    5: ["push", "pull", "cardio", "squat", "push", "rest", "pull"],
}


def _adjust_cardio(template, target):
    """按目标有氧次数调整模板：多了把 rest 改 cardio，少了把末尾 cardio 改回 rest。
    抽成小函数是为了让 build_weekly_split 主流程保持清晰。"""
    out = list(template)
    current = out.count("cardio")
    if target > current:
        for i, k in enumerate(out):
            if k == "rest" and current < target:
                out[i] = "cardio"
                current += 1
    else:
        # 从后往前改，保留前面的有氧节奏
        for i in range(len(out) - 1, -1, -1):
            if out[i] == "cardio" and current > target:
                out[i] = "rest"
                current -= 1
    return out


def build_weekly_split(strength_days, weight_kg, cardio_sessions=None) -> list[dict]:
    """生成一周七天的训练排布。纯函数：同样输入永远同样输出。

    strength_days: 力量训练天数，只接受 3/4/5（不含有氧，见前面的语义约定）。
    weight_kg:     用于 MET 估算每次消耗。
    cardio_sessions: 有氧次数；不传用模板缺省值。上限 = 7 - strength_days - 1
                     （至少留 1 天休息），传超抛 ValueError。

    返回 7 个 dict，字段对齐前端 PlanView：
      day / type / title / tag / duration_min / estimated_kcal / exercises
    注：前端字段名为 est_kcal，落库对接时把 estimated_kcal 映射过去即可。
    """
    if strength_days not in _WEEK_TEMPLATES:
        raise ValueError(f"strength_days 只支持 3/4/5，收到 {strength_days}")

    template = list(_WEEK_TEMPLATES[strength_days])
    max_cardio = 7 - strength_days - 1  # 至少留 1 天 rest
    default_cardio = template.count("cardio")
    n_cardio = default_cardio if cardio_sessions is None else cardio_sessions
    if not 0 <= n_cardio <= max_cardio:
        raise ValueError(f"cardio_sessions 需在 0..{max_cardio} 之间，收到 {cardio_sessions}")

    if n_cardio != default_cardio:
        template = _adjust_cardio(template, n_cardio)

    weekly = []
    for i, kind in enumerate(template):
        meta = _TRAIN_META[kind]
        kcal = 0
        if meta["met"] is not None:
            kcal = round(estimate_session_kcal(meta["met"], weight_kg, meta["minutes"]))
        weekly.append({
            "day": _WEEKDAYS[i],
            "type": kind,
            "title": meta["title"],
            "tag": meta["tag"],
            "duration_min": meta["minutes"],
            "estimated_kcal": kcal,   # 前端对应 est_kcal
            "exercises": [{"name": n, "prescription": p} for n, p in meta["exercises"]],
        })
    return weekly


def allocate_daily_intake(weekly, result: DeficitResult, current_kg,
                          mode=MODE_FLAT) -> list[dict]:
    """给每天写入 daily_intake_kcal / protein_g，返回新列表（不改入参）。

    默认 MODE_FLAT（普通用户）：每天固定 = baseline - dietary_deficit。
      → 这里必须用 dietary_deficit（饮食缺口），不是 D（总缺口）。
        若错用 D，训练消耗会被从饭里再扣一次 = 白练还挨饿，最易写错的一行。

    MODE_MATCHED（可选精细化）：摄入 = baseline + 当天消耗 - D
      → 消耗大的日子（蹲日）自动多吃，每天总缺口恒为 D；周期更长。
        休息日消耗 0 → 摄入 = baseline - D >= floor（由 clamp_deficit 保证）。

    protein_g 每天相同 = 1.6 × 当前体重。

    整周自检：两种模式的总缺口都应 = D × 天数（按天给 round 容差）。
    注意 flat 的自检隐含前提：日均训练消耗 <= MAX_DAILY_DEFICIT 且未被截断，
    否则 D 里的 training_gap 被压到 750，与真实消耗对不上，自检会报错——这是刻意
    保留的契约检查，能暴露 clamp_deficit 的口径问题。
    """
    if mode not in (MODE_FLAT, MODE_MATCHED):
        raise ValueError(f"mode 只支持 {MODE_FLAT}/{MODE_MATCHED}，收到 {mode}")

    allocated = []
    for day in weekly:
        d = dict(day)  # 浅拷贝，避免改动入参
        if mode == MODE_MATCHED:
            d["daily_intake_kcal"] = round(
                result.intake_baseline + day["estimated_kcal"] - result.daily_deficit
            )
        else:
            d["daily_intake_kcal"] = round(
                result.intake_baseline - result.dietary_deficit
            )
        d["protein_g"] = PROTEIN_G_PER_KG * current_kg
        allocated.append(d)

    weekly_gap = sum(
        (result.intake_baseline + day["estimated_kcal"]) - out["daily_intake_kcal"]
        for day, out in zip(weekly, allocated)
    )
    expected = result.daily_deficit * len(weekly)
    if abs(weekly_gap - expected) > len(weekly):  # 每天 round 误差最多 ~0.5，按天给容差
        raise ValueError(f"整周缺口自检失败：实算 {weekly_gap:.1f}，期望 {expected:.1f}")
    return allocated
