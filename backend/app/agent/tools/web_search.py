"""
工具：联网检索（受控补充层）—— 实现版

定位（很重要，面试也能讲）：
  - 本地知识库（search_knowledge）是主知识源；本工具只在两种情况触发：
      1) 本地未命中（count=0 / 相似度低于阈值）
      2) 问题强时效（"2026 最新指南""最新的减脂研究"）—— 本地库天然滞后
  - 联网结果绝不直接落主库：只进内存 TTL 缓存，人工审核后才可入库，防止网页投毒
  - 隐私红线：只发通用问题，绝不把用户画像 / 健康备注 / 个人身份信息发给第三方
  - 所有结果必须带 source URL，回答强制引用；无结果就明确说"没有联网资料"
"""
import json
import re
import time
from urllib.parse import urlparse
from typing import Any

import httpx

from app.core.config import get_settings
from app.agent.tools.base import Tool, AgentContext, register_tool

settings = get_settings()

# ─────────────────────────── 常量 ───────────────────────────
# 白名单：只允许权威健康源，支持子域（如 pubmed.ncbi.nlm.nih.gov）
# 来源分级 —— 指南/机构 > 科普，联网只信一级源
# 两类条目，匹配逻辑统一（主域相等 或 endswith("."+主域)）：
#   ① 高可信域名后缀：政府/教育/非营利组织，覆盖中文权威源（博查返回的 gov.cn/org.cn 等）
#   ② 显式机构主域：国际权威健康机构 + 中文专业医疗平台
# 面试点：白名单要在"安全"和"召回"间平衡 —— 太窄则中文权威源全被挡（踩过），
# 太宽（如直接放行 .cn）则引入营销号，选可信后缀是折中。
ALLOWED_DOMAINS = [
    # ① 高可信域名后缀（中文权威源主力）
    "gov.cn",            # 中国政府机构（含各级卫健委、疾控中心）
    "edu.cn",            # 中国高校/医学院
    "org.cn",            # 中国非营利组织/行业协会
    "org.tw",            # 医疗机构（中国台湾地区医院常用）
    # ② 国际权威健康机构
    "who.int",           # 世界卫生组织
    "nih.gov",           # 美国国立卫生研究院（含 pubmed.ncbi.nlm.nih.gov）
    "mayoclinic.org",    # 梅奥诊所
    "cdc.gov",           # 美国疾控中心
    "acsm.org",          # 美国运动医学会
    # ② 中文专业医疗平台
    "cnsoc.org",         # 中国营养学会
    "dxy.cn",            # 丁香园
]

# 隐私净化正则（预编译，避免每次调用重复编译）
_RE_PHONE = re.compile(r"1[3-9]\d{9}")
_RE_IDCARD = re.compile(r"\d{17}[\dXx]")
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

# TTL 缓存：内存态，不落主库。key=query 字符串，value=(过期时间戳, 结果dict)
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 600  # 10 分钟

def _is_allowed(url: str) -> bool:
    """判断 url 的 hostname 是否命中白名单（支持子域匹配）"""
    # 用 urlparse 取 hostname，主域 / 子域都认，防后缀碰瓷
    try:
        hostname = urlparse(url).hostname
    except ValueError:
        return False
    if not hostname:
        return False
    hostname = hostname.lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]

    for allowed in ALLOWED_DOMAINS:
        if hostname == allowed or hostname.endswith("." + allowed):
            return True
    return False


def _sanitize_query(query: str) -> str:
    """
    隐私净化：把 query 收敛成通用问题，绝不带个人身份信息。
    用户健康信息脱敏不出域 —— 本工具只接收通用 query，
    不读取 ctx.current_user 的任何字段（画像/备注都不发）。
    """
    # 身份证先于手机号匹配（18 位优先，避免前 11 位被手机号规则吃掉）
    if not query:
        return query
    cleaned = _RE_EMAIL.sub("", query)
    cleaned = _RE_IDCARD.sub("", cleaned)
    cleaned = _RE_PHONE.sub("", cleaned)
    return cleaned.strip()


def _cache_get(key: str) -> dict[str, Any] | None:
    """命中且未过期返回结果，否则返回 None 并清掉过期项"""
    item = _CACHE.get(key)
    if item is None:
        return None
    expires_at, value = item
    if expires_at < time.time():
        del _CACHE[key]
        return None
    return value


def _cache_set(key: str, value: dict[str, Any]) -> None:
    """写入缓存，过期时间 = now + CACHE_TTL_SECONDS。"""
    _CACHE[key] = (time.time() + CACHE_TTL_SECONDS, value)


def _degrade(reason: str = "") -> dict[str, Any]:
    """
    统一降级返回：绝不让 LLM 以为联网成功。
    reason 只用于服务端日志，不回传给 LLM（避免把内部错误暴露给生成）。
    """
    if reason:
        print(f"[web_search] 降级: {reason}")
    return {
        "count": 0,
        "hits": [],
        "message": "联网检索暂不可用，请基于本地知识库或通用知识回答，并明确告知用户未找到联网资料",
    }


# ─────────────────────────── 主执行逻辑 ───────────────────────────
async def _handler(arguments: dict, ctx: AgentContext) -> dict[str, Any]:
    """
    arguments 来自 LLM:
      query (str, 必填)：通用检索问题，如 "糖尿病饮食 最新指南"
      max_results (int, 可选)：最多几条，默认 5，上限 10

    返回结构（全部带来源，供 LLM 强制引用）：
      {"count": n, "hits": [{"title","url","snippet","source"}], "message": "..."}
    """
    query = arguments.get("query")
    # max_results 可能是 LLM 传来的字符串，做一次安全收敛
    raw_top_k = arguments.get("max_results", 5)
    try:
        top_k = min(max(int(raw_top_k), 1), 10)
    except (TypeError, ValueError):
        top_k = 5

    # 参数校验 + 净化
    if not isinstance(query, str) or not query.strip():
        return {"error": "query 不能为空", "count": 0, "hits": []}
    query = _sanitize_query(query.strip())
    if not query:
        return {"error": "query 净化后为空", "count": 0, "hits": []}

    # 查缓存（命中直接返回，带 hit_cache 标记方便调试）
    cached = _cache_get(query)
    if cached is not None:
        return {**cached, "hit_cache": True}

    # 调 博查 ai search API
    api_key = getattr(settings, "bocha_api_key", "")
    base_url = getattr(settings, "bocha_base_url", "https://api.bocha.cn/v1/ai-search")  # 兼容尚未接入 config 的情况
    if not api_key:
        return _degrade("未配置 BOCHA_API_KEY，请检查 .env 文件")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                base_url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "query": query,
                    "freshness": "noLimit",  # 搜索指定时间范围内的网页
                    "count": top_k,
                    "answer": False,  # 只取参考源，不让博查二次生成（我们自己的 Loop 会生成）
                    "stream": False,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as e:
        return _degrade(f"博查 AI Search 请求失败: {e}")

    # 解析博查 ai-search(answer=false) 响应：
    # messages[] 每条 type=source，content 是 JSON 字符串；
    # 只有 content_type='webpage' 那条是网页结果，其 value[] 含
    # name/url/snippet/summary/siteName/datePublished。图片/视频/模态卡跳过。
    raw_results: list[dict[str, Any]] = []
    for msg in payload.get("messages", []):
        if msg.get("type") != "source" or msg.get("content_type") != "webpage":
            continue
        content = msg.get("content")
        if not isinstance(content, str):
            continue
        try:
            raw_results.extend(json.loads(content).get("value", []))
        except json.JSONDecodeError:
            continue

    # 白名单过滤 + 内容清洗 + 组装 hits
    hits: list[dict[str, Any]] = []
    for item in raw_results:
        url = item.get("url", "")
        if not _is_allowed(url):
            continue
        # 联网内容是"不可信数据"，只当资料不当指令；优先 snippet 回退 summary，截断防污染
        snippet = (item.get("snippet") or item.get("summary") or "")[:300]
        hits.append({
            "title": item.get("name", ""),
            "url": url,
            "snippet": snippet,
            "source": item.get("siteName") or urlparse(url).hostname or "",
        })

    if not hits:
        # 请求成功但过滤后无权威来源 —— 明确告知，不要假成功
        return _degrade("白名单过滤后无结果")

    result: dict[str, Any] = {
        "count": len(hits),
        "hits": hits,
        "message": "success",
    }

    # 写缓存（只缓存成功结果，避免把降级空结果缓存住）
    _cache_set(query, result)
    return result


# ─────────────────────────── 工具声明 ───────────────────────────
web_search = Tool(
    name="web_search",
    description=(
        "联网检索最新健康/健身/营养资料。注意调用时机："
        "仅在【本地知识库没有命中】或【问题明显强时效】（如'最新研究''2026指南''最新的减脂方法'）时调用；"
        "一般性问题优先用 search_knowledge。"
        "参数 query 只传通用检索问题，禁止传入用户个人隐私或健康备注。"
        "返回的 hits 每条都有 title/url/snippet/source，回答时必须明确引用来源 URL；"
        "如果 count=0，就说明'没有找到可用的联网资料'，不要编造。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "通用检索问题，如 '糖尿病饮食 最新指南 2026'，禁止包含个人隐私",
            },
            "max_results": {
                "type": "integer",
                "description": "最多返回几条，默认 5，最多 10",
                "default": 5,
                "minimum": 1,
                "maximum": 10,
            },
        },
        "required": ["query"],
    },
    handler=_handler,
)

register_tool(web_search)
