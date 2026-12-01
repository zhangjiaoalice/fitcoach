"""
Moonshot / Kimi 客户端
封装对 /v1/chat/completions 接口的调用，把 message + tools 丢进去，拿回响应json
"""
import httpx
import logging
from app.core.config import get_settings
from typing import AsyncGenerator
import json

logger = logging.getLogger(__name__)

settings = get_settings()

async def chat_completion(
    messages: list[dict],
    tools: list[dict] | None = None,
    tool_choice: str | None = None,
) -> dict:
    """ 
    调 Moonshot 的对话接口
    参数：
        messages: [{"role": "system" / "user" / "tool" / "assistant", "content": ...}, ...]
        tools: 可选，工具定义列表（OpenAI 格式）
        tool_choice: 可选，"required" 强制模型必须调工具（用于计划类意图防空承诺）。
                     注意 kimi-k3 是 thinking 模型，只接受字符串 "required"，
                     不接受 {"type":"function",...} 指定具体函数（会报 specified incompatible）。
    返回：
        Moonshot 响应 JSON(完整对象，含 choices/usage 等)

    注：kimi-k3 等 reasoning 模型不接受自定义 temperature（只允许 1.0），
        所以这里不传 temperature，让服务端用默认值。
    """

    url = settings.moonshot_base_url + "/chat/completions"

    headers = {
        "Authorization": f"Bearer {settings.moonshot_api_key}",
        "Content-Type": "application/json"
    }

    # 构造请求体（kimi-k3 不允许自定义 temperature）
    payload = {
        "model": settings.moonshot_model,
        "messages": messages,
    }

    # 工具
    if tools:
        payload["tools"] = tools
    # 强制调工具（仅计划类意图首轮用；kimi-k3 只吃 "required" 字符串）
    if tool_choice:
        payload["tool_choice"] = tool_choice

    # 发送请求
    # timeout: LLM 的调用可能很慢， httpx 默认5s，一超时就认为api挂了，给LLM 调用留够时间
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        # 4xx/5xx 时先把 Moonshot 的错误 body 完整打出来，方便排错
        if response.status_code >= 400:
            logger.error(
                "[Moonshot %s] %s | model=%s | payload_keys=%s | "
                "messages_roles=%s | tools_provided=%s",
                response.status_code,
                response.text,
                payload.get("model"),
                list(payload.keys()),
                [m.get("role") for m in messages],
                bool(tools),
            )
        # 检查响应 response.raise_for_status() 会在4xx/5xx 时抛出异常，方便排错
        response.raise_for_status()
        # 返回解析后的dict
        return response.json()


async def chat_completion_stream(
    messages: list[dict],
    tools: list[dict] | None = None,
    tool_choice: str | None = None,
) -> AsyncGenerator[dict, None]:
    """
    流式调用moonshot
    yield 出来的每一项是 choices[0]: {"delta": {...}, "finish_reason":"..."}
    调用方按 delta.content 拼文本， 按delta.tool_calls 按 index 拼工具
    tool_choice: 同 chat_completion，计划类意图首轮传 "required" 强制调工具
    """

    url = settings.moonshot_base_url + "/chat/completions"

    headers = {
        "Authorization": f"Bearer {settings.moonshot_api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": settings.moonshot_model,
        "messages": messages,
        "stream": True
    }

    if tools:
        payload["tools"] = tools
    if tool_choice:
        payload["tool_choice"] = tool_choice

    async with httpx.AsyncClient(timeout=60) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            # 4xx/5xx 时打印 moonshot 的真实错误，方便排错
            if response.status_code >= 400:
                body = await response.aread()
                logger.error(
                    "[Moonshot stream %s] %s | model=%s | "
                    "messages_roles=%s | tools_provided=%s",
                    response.status_code,
                    body.decode("utf-8", errors="ignore"),
                    payload.get("model"),
                    [m.get("role") for m in messages],
                    bool(tools),
                )
            response.raise_for_status()

            # 逐行读 SSE 事件
            async for line in response.aiter_lines():
                if not line:
                    # 空行，跳过
                    continue
                if not line.startswith("data: "):
                    # 非 data: 开头的行，跳过
                    continue
                # 去掉 "data: " 前缀，解析 JSON
                payload_str = line[len("data: "):]
                if payload_str == "[DONE]":
                    return
                try:
                    # 从 payload_str 解析出 chunk，如果解析失败，跳过
                    chunk = json.loads(payload_str)
                except json.JSONDecodeError:
                    # 及少见的坏帧，跳过而不是崩掉整个应用
                    continue
                # Moonshot 每帧 choices 恒为1个，直接yield 出去，调用方少解析一层
                if chunk.get("choices"):
                    yield chunk["choices"][0]
