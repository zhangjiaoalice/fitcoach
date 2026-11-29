"""
web_search 工具的单元测试骨架（不需要 API key，纯函数级别）

运行（在 backend/ 下，用 venv）：
    .venv/bin/python -m pytest tests/test_web_search.py -v

敲完 web_search.py 的 TODO 1-4 后跑本文件，应该全绿。
TODO 5-10 的 handler 涉及联网，单独用真实 key 手动验证（见文件末尾说明）。
"""
import pytest

from app.agent.tools.web_search import _is_allowed, _sanitize_query, _cache_get, _cache_set


# ─────────────────────────── TODO 2: 白名单匹配 ───────────────────────────
@pytest.mark.parametrize("url,expected", [
    ("https://www.who.int/news/item/123", True),          # 主域 + www
    ("https://pubmed.ncbi.nlm.nih.gov/12345/", True),     # 子域
    ("https://mayoclinic.org/diseases/", True),
    ("https://www.gdyunan.gov.cn/health/123", True),      # 中文政府域（博查真实返回）
    ("https://www.xgcdc.cn/", False),                      # 疾控但非白名单后缀（个案，不自动放行）
    ("https://who.int.evil.com/fake", False),             # 伪装域（后缀碰瓷）
    ("https://evilgov.cn/fake", False),                    # 粘连伪造（gov.cn 前无点）
    ("https://example.com/article", False),               # 不在白名单
    ("not a url", False),                                  # 无法解析
])
def test_is_allowed(url, expected):
    # TODO: 如果 ALLOWED_DOMAINS 里加的域名和上面用例不一致，按你加的域名调整 expected
    assert _is_allowed(url) is expected


# ─────────────────────────── TODO 3: 隐私净化 ───────────────────────────
def test_sanitize_query_removes_phone():
    assert _sanitize_query("糖尿病饮食 13812345678 最新指南") == "糖尿病饮食  最新指南".strip()


def test_sanitize_query_removes_id_card():
    assert "110101199001011234" not in _sanitize_query(" consult 110101199001011234 糖尿病")


def test_sanitize_query_removes_email():
    assert "alice@example.com" not in _sanitize_query("alice@example.com 减脂饮食")


def test_sanitize_query_keeps_normal():
    assert _sanitize_query("  高蛋白饮食指南  ") == "高蛋白饮食指南"


# ─────────────────────────── TODO 4: 缓存读写 ───────────────────────────
def test_cache_roundtrip():
    _cache_set("q1", {"count": 1, "hits": [{"title": "t"}]})
    got = _cache_get("q1")
    assert got is not None
    assert got["count"] == 1


def test_cache_miss():
    assert _cache_get("__never_set__") is None


def test_cache_expired(monkeypatch):
    import app.agent.tools.web_search as ws

    fake_now = [1000.0]
    monkeypatch.setattr(ws.time, "time", lambda: fake_now[0])
    ws._cache_set("q2", {"count": 2})
    fake_now[0] += ws.CACHE_TTL_SECONDS + 1
    assert ws._cache_get("q2") is None, "过期项应返回 None"


# ─────────────────────────── handler 手动验证（不写进 pytest） ───────────────────────────
# 配好 TAVILY_API_KEY 后，在 python shell 里跑：
#   import asyncio
#   from app.agent.tools.web_search import _handler
#   from app.agent.tools.base import AgentContext
#   # ctx 需要一个真的 db/user 或按你的 handler 依赖构造假对象
#   r = asyncio.run(_handler({"query": "糖尿病饮食 最新指南"}, ctx))
#   print(r)
# 观察三件事：
#   1. count/hits 正常，每条 hit 都有 url 和 source
#   2. 所有 url 的 hostname 都在白名单内
#   3. 第二次相同 query 走缓存（可在 handler 里临时加 print 验证）
