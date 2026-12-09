"""
Langgraph 版 Agent Loop： 用 langgraph 重构run_agent 的while 循环

保持[入口签名 + 返回结构]一致
run_agent       (user_message, ctx, history, max_iterations) -> dict
run_agent_lg    (user_message, ctx, history, max_iterations) -> dict
返回: {"reply": str, "iterations": int,  "tool_calls": [{"name": "", "arguments": {}, "result": "..."}]}
"""
import json

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    ToolMessage,
    AIMessage,
)
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition


from app.agent.langgraph.state import AgentState
from app.agent.langgraph.tool_adapter import build_tools
from app.agent.loop import _build_system_prompt, _normalize_history, _detect_crisis, CRISIS_REPLY
from app.agent.tools.base import AgentContext
from app.core.config import get_settings


settings = get_settings()


# 1. 构造模型
def _build_model(tools: list):
    llm = ChatOpenAI(
        model=settings.moonshot_model,
        api_key=settings.moonshot_api_key,
        base_url=settings.moonshot_base_url,
    )
    
    return llm.bind_tools(tools)

# 2. 模型节点
def _make_call_model(model):
    """闭包工程：把model固定进节点，add_node 只接受单 state 参数"""
    async def call_model(state: AgentState) -> dict:
        ai_msg = await model.ainvoke(state["messages"])
        return {"messages": [ai_msg]}

    return call_model


# 3. 搭图
def build_graph(ctx: AgentContext):
    tools = build_tools(ctx)
    model = _build_model(tools)
    builder = StateGraph(AgentState)
    builder.add_node("agent", _make_call_model(model))
    builder.add_node("tools", ToolNode(tools)) # 工具节点，框架自带
    builder.add_edge(START, "agent")
    # agent 出来判断： 有 tool_calls 去tools,没有就 END
    builder.add_conditional_edges(
        "agent", tools_condition,
        {"tools": "tools", END:END}
    )
    builder.add_edge("tools", "agent") # 工具跑完回到模型

    return builder.compile() # 编译图


# 4. state: 手写版返回结构
def _state_to_result(state: dict) -> dict:
    reply = ""
    tool_calls = []
    ai_rounds = 0

    for m in state["messages"]:
        if isinstance(m, AIMessage):
            # 先记一轮 LLM 调用
            if m.tool_calls:
                ai_rounds += 1
                for tc in m.tool_calls:
                    tool_calls.append({
                        "name": tc["name"],
                        "arguments": tc["args"],
                        "result": ""
                    })
            elif m.content:
                reply = m.content # 无tool_calls 的文本 = 最终的回复

        elif isinstance(m, ToolMessage):
            # 按tool_call_id配对,把result填回对应那条
            for rec in tool_calls:
                if rec["result"] == "":
                    rec["result"] = m.content
                    break

    return {
        "reply": reply,
        "iterations": ai_rounds + 1 if reply else ai_rounds,
        "tool_calls": tool_calls,
    }

# 5. agent 入口
async def run_agent_lg(
    user_message: str,
    ctx: AgentContext,
    history: list[dict] | None = None,
    max_iterations: int = 10,
) -> dict:
    # 危机词前置拦截
    if _detect_crisis(user_message):
        return {
            "reply": CRISIS_REPLY,
            "iterations": 0,
            "tool_calls": [],
        }

    # 入口参数转成LangChain 消息对象（不是dict）
    initial_messages = [
        SystemMessage(content=_build_system_prompt()),
        *[
            (HumanMessage(content=m["content"] if m["role"] == "user"
            else AIMessage(content=m["content"])
            )
            for m in _normalize_history(history))
        ],
        HumanMessage(content=user_message)
    ]


    app = build_graph(ctx)

    result = await app.ainvoke(
        {"messages": initial_messages},
        # 一轮 = agent + tools 两个超步，所以 *2, 这里叫request_limit
        config={"recursion_limit": max_iterations * 2} 
    )
    return _state_to_result(result)



