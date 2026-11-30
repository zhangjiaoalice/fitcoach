from pydantic import BaseModel, ConfigDict
from datetime import datetime


class ChatIn(BaseModel):
    """前端发来的对话请求"""
    message: str
    # 会话内历史消息（前端维护，只含 user/assistant 文本）；无历史时为空
    history: list[dict] | None = None
    session_id: str | None = None

class ChatOut(BaseModel):
    """返回给前端的回复"""
    model_config = ConfigDict(from_attributes=True)  # type: ignore
    reply: str
    iterations: int
    tool_calls: list[dict] | None = None

class HistoryMessageOut(BaseModel):
    role: str
    content: str
    created_at: datetime

class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # type: ignore
    session_id: str
    count: int
    messages: list[HistoryMessageOut]