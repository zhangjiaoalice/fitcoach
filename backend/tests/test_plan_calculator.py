"""
plan_calculator.py 的单元测试（纯函数，不需要 DB / LLM / API key）

运行（在 backend/ 下，用 venv）：
    .venv/bin/python -m pytest tests/test_plan_calculator.py -v
"""
import pytest

from app.core.plan_calculator import (
    MODE_FLAT, MODE_MATCHED, GENDER_FLOOR, PROTEIN_G_PER_KG,
    calc_bmr, estimate_session_kcal, clamp_deficit,
    build_weekly_split, allocate_daily_intake,
)


# ─────────────────────────── 公共夹具 ───────────────────────────
def make_week(weight=80):
    """3 天力量的周计划，后面多个用例复用。"""
    return build_weekly_split(3, weight_kg=weight)


def weekly_kcal(week):
    return sum(d["estimated_kcal"] for d in week)


# ─────────────────────────── TODO 1: 基础计算 ───────────────────────────
def test_bmr_male():
    # Mifflin-St Jeor 男：10w + 6.25h - 5a + 5
    # 手算 30岁/175cm/80kg 的期望值，填进 assert
    bmr = calc_bmr("male", 30, 175, 80)
    assert bmr == pytest.approx(1748.75)


def test_bmr_female():
    # 女：同公式 -161
    # 手算 28岁/165cm/60kg 的期望值
    bmr = calc_bmr("female", 28, 165, 60)
    assert bmr == pytest.approx(1330.25)


def test_session_kcal_linear():
    # 时长翻倍，消耗翻倍（MET 线性）
    k1 = estimate_session_kcal("strength", 70, 30)
    k2 = estimate_session_kcal("strength", 70, 60)
    # 断言 k2 == 2 * k1（用 pytest.approx）
    assert k2 == pytest.approx(2 * k1)


def test_session_kcal_unknown_met_raises():
    # 未知 met_type 应抛 KeyError
    with pytest.raises(KeyError):
        estimate_session_kcal("swimming", 70, 30)


# ─────────────────────────── TODO 2: 默认口径 = flat ───────────────────────────
def test_default_mode_is_flat():
    week = make_week()
    # 不传 mode 的结果，应和显式 flat 完全相等
    default = clamp_deficit(1500, "male", 80, 70, weekly_kcal(week))
    explicit = clamp_deficit(1500, "male", 80, 70, weekly_kcal(week), mode=MODE_FLAT)
    # 断言两者相等（dataclass 可直接 ==）
    assert default == explicit


# ─────────────────────────── TODO 3: bug1 回归 - training_burn 除以 7 ───────────────────────────
def test_training_burn_divides_by_7():
    week = make_week()
    wk = weekly_kcal(week)
    r = clamp_deficit(1500, "male", 80, 70, wk)
    #  training_burn 应等于 wk / 7，不是 wk / plan_days
    expected = wk / 7
    assert r.training_burn == pytest.approx(expected)


# ─────────────────────────── TODO 4: bug2/3 回归 - 延长判断与天数 ───────────────────────────
def test_small_goal_no_extension():
    week = make_week()
    # 只减 1kg，90 天够用，不该延长
    r = clamp_deficit(1500, "male", 72, 71, weekly_kcal(week))
    # 断言 extended 为 False，plan_days 保持 90
    assert r.extended is False
    assert r.plan_days == 90


def test_big_goal_extension_recomputes_days():
    from math import ceil

    week = make_week()
    r = clamp_deficit(1500, "male", 80, 70, weekly_kcal(week))  # 减 10kg
    total = 10 * 8800
    # TODO: 断言 extended 为 True
    #       且 plan_days == ceil(total / D / 7) * 7（用 r.daily_deficit 当 D）
    assert r.extended is True
    assert r.plan_days == ceil(total / r.daily_deficit / 7) * 7


# ─────────────────────────── bug4 回归 - 非减重短路 ───────────────────────────
def test_non_weightloss_returns_zero():
    week = make_week()
    r = clamp_deficit(1500, "male", 70, 75, weekly_kcal(week))  # 增肌目标
    #  daily_deficit == 0 且 extended is False
    assert r.daily_deficit == 0
    assert r.extended is False


# ─────────────────────────── bug5 回归 - 蛋白用 current_kg ───────────────────────────
def test_protein_uses_current_kg():
    week = make_week()
    r = clamp_deficit(1500, "male", 80, 70, weekly_kcal(week))
    # protein_g == PROTEIN_G_PER_KG * 80
    assert r.protein_g == PROTEIN_G_PER_KG * 80


# ─────────────────────────── bug6 回归 - floor>=baseline 抛错 ───────────────────────────
def test_floor_gte_baseline_raises():
    # BMR 1000 → baseline 1200；女性下限 1200 → floor>=baseline
    # 断言抛 ValueError
    with pytest.raises(ValueError):
        clamp_deficit(1000, "female", 60, 55, 500)


# ─────────────────────────── 分配 - flat 每天固定 ───────────────────────────
def test_flat_intake_constant():
    week = make_week()
    r = clamp_deficit(1500, "male", 80, 70, weekly_kcal(week), mode=MODE_FLAT)
    plan = allocate_daily_intake(week, r, current_kg=80, mode=MODE_FLAT)
    intakes = [d["daily_intake_kcal"] for d in plan]
    # 7 天摄入全相等，且 == round(intake_baseline - dietary_deficit)
    assert intakes == [round(r.intake_baseline - r.dietary_deficit)] * 7


# ─────────────────────────── 分配 - matched 蹲日多吃 ───────────────────────────
def test_matched_more_on_squat_day():
    week = make_week()
    r = clamp_deficit(1500, "male", 80, 70, weekly_kcal(week), mode=MODE_MATCHED)
    plan = allocate_daily_intake(week, r, current_kg=80, mode=MODE_MATCHED)
    squat = next(d for d in plan if d["type"] == "squat")
    rest = next(d for d in plan if d["type"] == "rest")
    # 蹲日摄入 > 休息日摄入
    assert squat["daily_intake_kcal"] > rest["daily_intake_kcal"]


# ─────────────────────────── 两模式整周缺口守恒 ───────────────────────────
def test_two_modes_same_weekly_gap():
    week = make_week()
    wk = weekly_kcal(week)
    gaps = []
    for mode in (MODE_FLAT, MODE_MATCHED):
        r = clamp_deficit(1500, "male", 80, 70, wk, mode=mode)
        plan = allocate_daily_intake(week, r, current_kg=80, mode=mode)
        gap = sum(
            (r.intake_baseline + w["estimated_kcal"]) - p["daily_intake_kcal"]
            for w, p in zip(week, plan)
        )
        gaps.append(gap)
    # 每个模式内部守恒：gap == D * 7
    assert abs(gaps[0] - 507 * 7) <= 7
    assert abs(gaps[1] - 300 * 7) <= 7


def test_intake_never_below_floor():
    week = make_week()
    wk = weekly_kcal(week)
    floor = max(1500, GENDER_FLOOR["male"])
    for mode in (MODE_FLAT, MODE_MATCHED):
        r = clamp_deficit(1500, "male", 80, 70, wk, mode=mode)
        plan = allocate_daily_intake(week, r, current_kg=80, mode=mode)
        # 每天摄入都 >= floor
        for d in plan:
            assert d["daily_intake_kcal"] >= floor


# ─────────────────────────── 11: 排布结构 ───────────────────────────
@pytest.mark.parametrize("strength_days", [3, 4, 5])
def test_weekly_split_structure(strength_days):
    week = build_weekly_split(strength_days, weight_kg=80)
    # 断言
    #   - len(week) == 7
    #   - 蹲恰好 1 次
    #   - 休息至少 1 天
    #   - 每天字段齐全（day/type/title/tag/duration_min/estimated_kcal/exercises）
    assert len(week) == 7
    assert sum(d["type"] == "squat" for d in week) == 1
    assert sum(d["type"] == "rest" for d in week) >= 1
    for d in week:
        assert "day" in d
        assert "type" in d
        assert "title" in d
        assert "tag" in d
        assert "duration_min" in d
        assert "estimated_kcal" in d
        assert "exercises" in d


def test_cardio_sessions_bounds():
    # 5 天力量最多 1 次有氧（至少留 1 天休息）
    # cardio_sessions=3 应抛 ValueError
    with pytest.raises(ValueError):
        build_weekly_split(5, 80, cardio_sessions=3)


def test_invalid_strength_days_raises():
    # strength_days=2 应抛 ValueError
    with pytest.raises(ValueError):
        build_weekly_split(2, 80)
