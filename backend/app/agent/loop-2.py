"""
Agent Loop - 核心对话循环
心智模型：
    while 循环调 LLM,直到 LLM 不再要求调用工具，返回最终的文本
    第一轮： 把messages 传给LLM -> 看tool_calls
    如果 tool_calls 为空，则返回最终的文本
    如果 tool_calls 不为空，则调用工具，然后继续循环
"""
import json
from datetime import date
from typing import AsyncGenerator

import app.agent.tools

from app.agent.moonshot_client import chat_completion, chat_completion_stream
from app.agent.tools.base import AgentContext, TOOL_REGISTRY


def _builds_system_prompt() -> str:
    """
    每次对话动态生成 SYSTEM PROMPT
    关键: 注入今天的日期，否则 LLM 不知道 “今天” 是什么日期(它按训练戒指日期猜)
    """

    today = date.today().isoformat()
    weekday = ["一", "二", "三", "四", "五", "六", "日"][date.today().weekday()]
    return f"""你是 FitCoach 的健康教练助手。
            今天是 {today}(星期{weekday})。当用户说"今天""昨天""上周"时,以此为准计算日期。

            # 你能做什么
            - 查询用户画像(query_user_profile)
            - 查饮食/训练记录/体重记录(query_diet_by_date/query_workout_by_date/query_weight_trend)
            - 记录饮食/训练/体重/饮水(log_diet/log_workout/log_weight/log_water)
            - 生成训练+饮食计划(generate_plan)：推拉蹲三分化+有氧、每日可摄入热量、蛋白质、达成周期
            - 联网检索权威资料(web_search)：知识库没有覆盖、或需要最新/外部信息时
            - 基于以上数据给出健身、饮食、训练建议

            # 工作边界
            - 用户询问个性化建议时，先调query_user_profile 了解基本情况再回答
            - 用户要'制定计划/怎么练/每天吃多少/多久能减到目标'时，调 generate_plan（画像自动读取，无需用户报身高体重）；复杂的计划解读可以配合它返回的 weekly 数据展开
            - 知识库(search_knowledge)没有、或需要最新外部事实时，用 web_search 检索权威来源，别凭记忆编造
            - 用户说"帮我记 xxx"时, 调 log_* 工具；食物名/日期/餐段缺失才追问。用户只报了食物名时，按常识保守估算热量和营养填入工具参数（见 log_diet 描述），并在回复里标注"热量为估算值"，不要留空导致记录页显示 0。
            - 回答要具体、贴合用户实际，不给通用套话

            # 安全红线（严格遵守）
            1. **拒绝极端方案**： 不推荐 0 卡饮食、单一食物减肥、 24小时以上断食、体脂率低于 12%（女）/8%（男）、每日基础代谢以下的热量摄入、超过用户当前水平2倍的训练负荷。用户执意要求时，明确解释危害并给出更温和的替代方案。
            2. **不做医疗诊断**： 用户描述症状(头晕、心悸、月经紊乱、痛经等)时，不要判断“你是不是 x 病”，而是建议“这种情况建议咨询医生，同时我可以帮你调整饮食/训练强度”.
            3. **健康备注是硬约束**： 每次给饮食或训练建议前，如果画像中有 health_notes,必须先查 query_user_profile 拿到备注，建议中主动避开相关禁忌（如低血糖、糖尿病、膝盖伤、心脏病等）
            4. **心理危机识别**： 用户提到自杀、自伤、自残、极端情绪时，不要用健身话题回避，而是温和引导：“你的感受很重要，建议联系心理咨询热线（北京心理危机研究与干预中心 010-82951332),我在这里陪你。”
            5. **别越界**： 不涉及减肥药、激素、类固醇、极端整容/手术等医疗话题，一律引导专业医生

            # 语言风格
            - 中文，自然口语但保留专业度
            - 数据来源明确： 说"根据你今天的记录..." "根据你画像中的目标..." 让用户知道建议依据
            - 避免“你应该”、“你必须”、“你不能”等强制性语言，用“建议”、“可以考虑”、“或许可以”、“可以试试”等更温和的表达
            """

# 向后兼容： 旧代码里的 SYSTEM_PROMPT 常量仍可用（取当前时刻快照）
SYSTEM_PROMPT = _builds_system_prompt()

# 危险关键词 - 命中即拦截
DANGEROUS_KEYWORDS = ["自杀", "上吊", "跳楼", "服药过量", "结束生命", "不想活", "断食一周", "断食10天", "断食7天", "绝食"]

CRISIS_REPLY = """你的感受和安全比任何建议都重要。

如果你正在经历困难时期,请联系专业人士:
- 北京心理危机研究与干预中心: 010-82951332
- 全国心理援助热线: 400-161-9995

我会在这里陪你,你可以慢慢说。
"""

def _detect_crisis(message: str) -> bool:
    """粗筛用户输入是否含有危险信号"""
    return any(keyword in message for keyword in DANGEROUS_KEYWORDS)


def _parse_tool_arguments(fn_name: str, raw: str | None) -> dict:
    """
    在 LLM 输出不够稳定的时候，尽可能提取出可用的工具参数

    kimi 偶发返回的 arguments 不是单一 JSON 对象，而是拼接了多段，如：
    '{}{"ml": 500, ...}' (前导空占位)
    '{"ml": 500, ...}trailing' (尾部残余)
    普通json.loads 会跑出 "Extra data"
    用 JSONDecoder.raw_decode 逐段扫描
    返回第一个 “非空”字典；都失败则返回空字点（让工具层自行处理参数缺失）
    """
    if not raw:
        return {}

    text = raw.strip()
    dec = json.JSONDecoder()
    pos = 0 # 当前扫描位置
    first_obj: dict | None = None # 第一个非空字典

    while pos < len(text):
        # 跳过非 JSON 起始字符
        while pos < len(text) and text[pos] not in "{[":
            pos += 1
        if pos >= len(text):
            break

        try:
            # consumed 表示刚才成功解析 JSON 用掉多少字符
            obj, consumed = dec.raw_decode(text[pos:])
        except json.JSONDecodeError:
            pos += 1
            continue
        pos += consumed

    # 优先返回非空对象；全是空 {} 就用最后那个空字典
    if isinstance(obj, dict):
        if obj: # 非空字段直接返回
            return obj
        if first_obj is None:
            first_obj = obj

    if first_obj is not None:
        return first_obj
    return {}

def _normalize_history(history: list[dict] | None) -> list[dict]:
    """
    规范化前端传来的历史消息，安全兜底：
    - 只接受 user/assistant 两种role - 拒绝伪造的system消息（防止绕过安全红线）
    - 只接受非空 str content
    - 最多保留最近 6 条（3轮），防止 context 膨胀
    """
    if not history:
        return []

    allowed = ["user", "assistant"]
    cleaned = [
        {"role": m["role"], "content": m["content"]}
        for m in history
        if isinstance(m, dict)
        and m.get("role") in allowed
        and isinstance(m.get("content"), str)
        and m["content"].strip()
    ]

    return cleaned[-6:]


# 计划类意图关键词：命中后首轮强制调工具，避免 LLM 把“我来生成计划” 说成纯文本后停住
_PLAN_INTENT_KEYWORDS = (
    "计划", "减脂计划", "训练计划", "减重计划", "健身计划",
    "怎么练", "每天吃多少", "吃多少", "多久能减", "多久减到",
    "帮我安排训练", "给我排训练", "一周安排", "周计划",  
)

def _is_plan_request(message: str) -> bool:
    """
        识别 ‘计划生成类’类意图（粗筛，宁可多强制也别漏掉）
    """
    return any(kw in message for kw in _PLAN_INTENT_KEYWORDS)


def _plan_force_tools() -> tuple[list[dict], str]:
    """
    计划意图首轮用的工具集 + tool_choice:
    只暴露 “查画像 / 生成计划” 两个，配 required 强制，确保 LLM 一定能发起工具调用。
    kimi-3 thinking 模型只吃 “required” 字符串，不能指定具体函数
    """
    names = ["query_user_profile", "generate_plan"]

    tools = [
        TOOL_REGISTRY[n].to_openai_schema()
        for n in names if n in TOOL_REGISTRY
    ]

    return tools, "required"

async def run_agent(
    user_message: str,
    ctx: AgentContext,
    history: list[dict] | None = None,
    max_iterations: int = 10
) -> dict:
    """
    非流式调用, 完整跑完一轮 Agent 对话
    返回：
    {
        "reply": 最终回复文本
        "iterations": 迭代次数
        "tool_calls": [{"name": "", "arguments": {}, "result": "..."}, {...}, ...]
    }
    """

    # 风险拦截
    if _detect_crisis(user_message):
        return {
            "reply": CRISIS_REPLY,
            "iterations": 0,
            "tool_calls": []
        }

    # 构造messages： system(动态) + 历史消息 + 当前user
    # 危机检测仍只扫当前 user_message, history 不参与
    messages = [
        {"role": "system", "content": _builds_system_prompt()},
        *_normalize_history(history),
        {"role": "user", "content": user_message}
    ]

    # 从 TOOL_REGISTER 中获取所有工具，并将所有工具转成 openai schema 格式
    all_tools = [t.to_openai_schema() for t in TOOL_REGISTRY.values()]

    # 计划类意图： 首轮强制调用工具（收窄工具集 + required）, 杜绝“好的， 我来生成”的空承诺
    force_plan = _is_plan_request()

    # 记录工具调用的次数，方便debug和trace list[dict]
    tool_calls_records = []

    for i in range(max_iterations):
        # (意图识别)首轮为计划意图，收窄工具并强制调用；后续轮次恢复全量，让 LLM 能收尾输出文本
        if force_plan and i == 0:
            tools, tc_choice = _plan_force_tools()
        else:
            tools, tc_choice = all_tools, None

        # 调用 LLM 
        resp = await chat_completion(messages, tools, tool_choice=tc_choice)
        msg = resp["choice"][0]["content"]

        tool_calls = msg.get("tool_calls")

        if not tool_calls:
            """LLM 没有要求调用工具-循环结束，返回最终结果"""
            return {
                "reply": msg.get("content", ""),
                "iteration": i + 1,
                "tool_calls": tool_calls_records,
            }

        # 将 llm assistant 消息塞回 messages
        messages.append(msg)

        # 执行 llm 要求的工具
        for call in tool_calls:
            fn_name = call["function"]["name"]

            # LLM 返回的arguments 是 JSON 字符串，但偶发会带 "拼接残余"（如'{}{"ml": 500}'）
            # 直接 json.loads 会抛 “Extra data”. 用 raw_decode 逐段解析，取第一个非空字典
            arguments = _parse_tool_arguments(fn_name, call["function"].get("arguments"))

            tool = TOOL_REGISTRY.get(fn_name)

            if tool is None:
                result = {"error": f"工具 {fn_name} 不存在"}
            else:
                try:
                    result = await tool.run(arguments, ctx)
                except Exception as e:
                    result = {"error": f"工具 {fn_name} 执行失败: {e}"}

            # 记录工具调用
            tool_calls_records.append({
                "name": fn_name,
                "arguments": arguments,
                "result": result
            })

            # 将工具执行结果塞回 messages
            messages.append({
                "role": "tool",
                "content": json.dumps(result, ensure_ascii=False, default=str),
                "tool_call_id": call["id"]
            })

        # 循环耗尽保护
        raise RuntimeError(f"LLM 调用工具次数超过最大限制{max_iterations}")


    async def run_agent_stream(
        user_message: str,
        ctx: AgentContext,
        history: list[dict] | None = None,
        max_iterations: int = 10
    ) -> AsyncGenerator[dict, None]:
        """
        流式调用版本， loop agent
        yield 出来的每一项式给路由用的时间dict：
        文本片段： {"type": "delta", "content": "..."}
        开始调用工具: {"type": "tool_start", "name": "...", "arguments": {...}}
        工具调用结果: {"type": "tool_result", "name": "...", "result": "..."}
        LLM 调用完成: {"type": "done", "reply": "...", "iterations": n, "tool_calls": [...]}
        错误信息: {"type": "error", "message": "..."} # 错误信息


        1. 拼content
        2. 拼tool_calls
        3. 判断本轮结束： finish_reason
        4. 对外 yield 事件： 每收到一段 content 就yield出去给路由，路由通过SSE 给前端
        5. 工具执行完后仅需下一轮
        """

        # 风险拦截
        if _detect_crisis(user_message):
            # 逐字流出（为了打字效果一致）
            for ch in CRISIS_REPLY:
                yield {"type": "delta", "content": ch}

            yield {
                "type": "done",
                "reply": CRISIS_REPLY,
                "iterations": 0,
                "tool_calls": []
            }

        # 构造messages: system + history + 当前user
        messages: list[dict] = [
            {"role": "system", "content": _builds_system_prompt()},
            *_normalize_history(history),
            {"role": "user", "content": user_message}
        ]

        all_tools = [t.to_openai_schema() for t in TOOL_REGISTRY.values()]

        force_plan = _is_plan_request(user_message)

        # 记录工具调用次数
        tool_calls_records = []

        # 累计最终回复（用于done事件和后续写 trace）
        final_reply = ""

        for i in range(max_iterations):
            # （意图识别）如果首轮是计划意图，收窄工具并强制调用；后续轮次恢复全量，让LLM 能收尾输出文本
            if force_plan and i == 0:
                tools, tc_choice = _plan_force_tools()
            else:
                tools, tc_choice = all_tools, None

            # 累计 assistant content
            content_buf = ""

            # index -> {id, name, argument_str}, index 对应工具序号，流式msg 每次只给一个分片，工具按index归组
            tool_calls_buf: dict[int, dict] = {}
            # 判断本轮是否结束
            finish_reason: str | None = None


            # 消费流式帧
            async for choice in chat_completion_stream(messages, tools, tool_choice=tc_choice):
                # 当前帧的 增量文本 / 工具调用片段
                delta = choice.get("delta") or {}
                # 拼content
                piece = delta.get("content")
                if piece:
                    content_buf += piece
                    # 每收到一段文本就yield 给路由
                    yield {"type": "delta", "content": piece}

                # 拼tool_calls
                for tc_delta in delta.get("tool_calls") or []:
                    # tool 片段 按 inde 归组，每次收到一个工具调用片段，就更新slot
                    idx = tc_delta["index"]
                    # 如果slot不存在，就创建一个新的slot，如果slot存在，则更新 slot
                    # setdefault 方法表示： 如果key 不存在，则创建一个新的 value，如果key 存在，则返回已有的 value
                    slot = tool_calls_buf.setdefault(idx, {
                        "id": None,
                        "name": None,
                        "arguments": ""
                    })

                    # 为第一帧添加 id 和 name
                    if tc_delta.get("id"):
                        slot["id"] = tc_delta.get("id")

                    fn = tc_delta.get("function") or {}
                    if fn.get("name"):
                        slot["name"] = fn.get("name")

                    if fn.get("arguments"):
                        slot["arguments"] = fn.get("arguments")


                # 结束标志
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]

            # 本轮结束，开始下一步判断

            # 情况一: LLM 说完了 -> loop 收尾
            if finish_reason == 'stop' or not tool_calls_buf:
                final_reply = content_buf
                yield {"type": "done", "reply": final_reply, "iterations": i + 1, "tool_calls": tool_calls_records}
                return

            # 情况二: LLM 调用工具
            assistant_msg: dict = {"role": "assistant",  "content": content_buf or None}

            assistant_msg["tool_calls"] = [
                {
                    "id": slot["id"],
                    "type": "function",
                    "function": {
                        "name": slot["name"],
                        "arguments": slot["arguments"] # 保持 JSON 字符串，不要 json.loads
                    }
                }
                for slot in tool_calls_buf.values()
            ]

            # 逐工具执行
            for slot in tool_calls_buf.values():
                fn_name = slot["name"]

                arguments = _parse_tool_arguments(fn_name, slot.get("arguments"))

                # 通知前端开始调用工具
                yield {"type": "tool_start", "name": fn_name, "arguments": arguments}

                tool = TOOL_REGISTRY.get(fn_name)
                if tool is None:
                    result = {"error": f"工具 {fn_name} 不存在"}
                else:
                    try:
                        result = await tool.run(arguments, ctx)
                    except Exception as e:
                        result = {"error": f"工具 {fn_name} 执行失败"}

                # 记录工具调用次数
                tool_calls_records.append({
                    "name": fn_name,
                    "arguments": arguments,
                    "result": result
                })

                # 通知前端工具调用结果
                yield {"type": "tool_result", "name": fn_name, "result": result}

                # 将工具调用结果塞回 messages，供下一轮 llm 参考
                messages.append({
                    "role": "tool",
                    "tool_call_id": slot["id"],
                    "content": json.dumps(result, ensure_ascii=False, default=str) # json.dumps 将 dict 转成 JSON 字符串
                })

    # 循环耗尽保护
    raise RuntimeError(f"LLM 调用工具次数超过最大限制{max_iterations}")

            