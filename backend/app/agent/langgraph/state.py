"""
Langgraph 版 Agent 状态定义
对照手写版 loop.py:
    - 手写版用`messages = []` 这个list，每轮 `messages.append(...)` 手动累积
    - Langgraph 把 “怎么累积” 声明在 State 的注解（Reducer）中，节点只返回增量
"""
# Annotated[类型, 元数据] ： 给类型附加额外信息
from typing import Annotated, TypedDict
from langgraph.graph.message import add_messages
from app.agent.tools.base import AgentContext

# messages: Annotated[list, add_messages]：messages 的类型是list， 当节点返回新的 messages 时，不要直接覆盖旧值
# 用 add_message 把旧消息和新消息合并起来
# TypedDict: 用于定义字典结构
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]