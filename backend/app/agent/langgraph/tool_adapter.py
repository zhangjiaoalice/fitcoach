"""
将手写版的 tool 桥接成 LangChain 工具

手写版工具（app/agent/tools/*.py）
LangChain 工具（app/agent/langchain/tools/*.py）
    - Tool 对象： name + description + parameters(JSON Schema) + handler(arguments, ctx)
    - hanlder 靠 ctx 拿 db 和 current_user


LangChain 的工具
    - @tool 装饰的纯函数，类型注解自动生成 JSON Schema
    - 问题是： 纯函数怎么拿到 ctx(user/db)
"""
import json

from langchain_core.tools import BaseTool, StructuredTool

from app.agent.tools.base import AgentContext, TOOL_REGISTRY

def build_tools(ctx: AgentContext) -> list[BaseTool]:
    """
    把 TOOL_REGISTRY 里的手写工具转换成 LangChain 工具
    """
    def make_runner(tool):
        async def _run(**kwargs):
            result = await tool.handler(kwargs, ctx)
            # ToolMessage.content 必须是字符串，dict要序列化
            if not isinstance(result, str):
                result = json.dumps(result, ensure_ascii=False, default=str)
            return result
        return _run

    tools = []
    for name, t in TOOL_REGISTRY.items():
        tools.append(StructuredTool(
            name=name,
            description=t.description,
            coroutine=make_runner(t),
            args_schema=t.parameters,
        ))
    return tools