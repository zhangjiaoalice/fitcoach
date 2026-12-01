"""
generate_plan 工具层的单元测试（mock ctx，不需要真实 DB）

运行（在 backend/ 下，用 venv）：
    .venv/bin/python -m pytest tests/test_generate_plan.py -v

测试重点：工具层的"组装逻辑"——取数、参数校验、频率 clamp、字段映射、
安全提示注入。纯函数的算术由 test_plan_calculator.py 覆盖，这里不重复。

mock 的核心：把 profile_service.get_profile 换成 AsyncMock（因为它是 async 函数），
返回假画像；ctx 只需 db 占位 + current_user.id。
"""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.agent.tools.generate_plan import _handler


def make_profile(**overrides):
    """构造假画像（SimpleNamespace 代替 ORM 对象）。"""
    profile = SimpleNamespace(
        id=1,
        gender="male",
        age=30,
        height_cm=Decimal("175"),
        current_weight_kg=Decimal("80"),
        target_weight_kg=Decimal("70"),
        training_days_per_week=3,
        health_notes="膝盖有旧伤",
    )
    for k, v in overrides.items():
        setattr(profile, k, v)
    return profile


async def call_handler(profile, arguments=None):
    """统一入口：patch 掉 get_profile，调 _handler。"""
    ctx = SimpleNamespace(db=object(), current_user=SimpleNamespace(id=1))
    with patch(
        "app.agent.tools.generate_plan.profile_service.get_profile",
        new=AsyncMock(return_value=profile),
    ):
        return await _handler(arguments or {}, ctx)


# ─────────────────────────── 默认 flat 分支 ───────────────────────────
async def test_default_flat():
    r = await call_handler(make_profile())
    assert "error" not in r
    assert r["mode"] == "flat"
    assert r["bmr"] > 0
    assert r["plan_days"] > 0
    assert len(r["weekly"]) == 7


async def test_weekly_fields_mapped_to_frontend():
    r = await call_handler(make_profile())
    first = r["weekly"][0]
    # 前端字段齐全
    for key in ("day", "type", "title", "tag", "duration_min",
                "est_kcal", "daily_intake_kcal", "protein_g", "exercises"):
        assert key in first
    # 纯函数内部字段没有泄漏到返回里
    assert "estimated_kcal" not in first


async def test_safety_notice_injected():
    r = await call_handler(make_profile(health_notes="膝盖有旧伤"))
    assert r["_safety_notice"] is not None
    assert "膝盖有旧伤" in r["_safety_notice"]


async def test_no_health_notes_no_warning():
    r = await call_handler(make_profile(health_notes=None))
    assert r["_safety_notice"] is None


# ─────────────────────────── 参数校验 ───────────────────────────
async def test_matched_mode():
    r = await call_handler(make_profile(), {"mode": "matched"})
    assert r["mode"] == "matched"


async def test_invalid_mode_falls_back():
    r = await call_handler(make_profile(), {"mode": "bogus"})
    assert r["mode"] == "flat"


async def test_frequency_clamped():
    # 画像 6 天 -> clamp 到 5，并给出说明
    r = await call_handler(make_profile(training_days_per_week=6))
    assert r["freq_adjusted_reason"] is not None
    assert "6" in r["freq_adjusted_reason"]


async def test_no_clamp_when_valid():
    r = await call_handler(make_profile(training_days_per_week=3))
    assert r["freq_adjusted_reason"] is None


async def test_strength_days_arg_overrides_profile():
    # 当次传 5 天，覆盖画像的 3 天；5 天合法，不该触发调整
    r = await call_handler(
        make_profile(training_days_per_week=3), {"strength_days": 5}
    )
    assert r["freq_adjusted_reason"] is None
    strength = sum(d["type"] in ("push", "pull", "squat") for d in r["weekly"])
    assert strength == 5


# ─────────────────────────── 错误分支 ───────────────────────────
async def test_no_profile_returns_error():
    ctx = SimpleNamespace(db=object(), current_user=SimpleNamespace(id=1))
    with patch(
        "app.agent.tools.generate_plan.profile_service.get_profile",
        new=AsyncMock(return_value=None),
    ):
        r = await _handler({}, ctx)
    assert "error" in r


async def test_low_bmr_returns_error_not_raise():
    # BMR 太低 -> clamp_deficit 抛 ValueError -> 工具层转成 error，不冒泡
    # 关键：要让 floor >= baseline。
    #   female floor = 1200，baseline = BMR * 1.2
    #   所以需要 BMR <= 1000 才能触发保护
    # 原来 female/150cm/45kg 的 BMR=1076，baseline≈1291 > 1200，不触发。
    # 换成 female/40岁/140cm/40kg：BMR = 400+875-200-161 = 914，baseline≈1097 < 1200 -> 触发。
    r = await call_handler(
        make_profile(
            gender="female",
            age=40,
            height_cm=Decimal("140"),
            current_weight_kg=Decimal("40"),
            target_weight_kg=Decimal("35"),
        )
    )
    assert "error" in r
