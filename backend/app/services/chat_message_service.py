"""
会话消息的读写 - 情景记忆的存取层
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.chat_message import ChatMessage

MAX_HISTORY = 3 # 最近3条消息

async def load_history(
        db: AsyncSession,
        user_id: int,
        session_id: str,
        limit: int = MAX_HISTORY
) -> list[dict]:
    """
    读出该会话最近N条消息，按时间正序返回[{role, content}]
    """
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit)
    )

    result = await db.execute(stmt)
    rows = result.scalars().all()
    # 反转成正序（早 -> 晚），转成dict
    return [
        {
            "role": m.role,
            "content": m.content
        }
        for m in reversed(rows)
    ]


async def save_turn(
        db: AsyncSession,
        user_id: int,
        session_id: str,
        user_message: str,
        reply: str
) -> None:
    """
    把本轮 user + assistant 两条落库
    """
    messages = [ChatMessage(user_id=user_id, session_id=session_id, role="user", content=user_message)]
    # 空reply 不存
    if reply:
        messages.append(ChatMessage(user_id=user_id, session_id=session_id, role="assistant", content=reply))
    db.add_all(messages)
    await db.commit()
    await db.refresh(messages[0])
    if len(messages) > 1:
        await db.refresh(messages[1])


async def list_session_messages(db: AsyncSession, user_id: int, session_id: str) -> list[dict]:
    """
    读出该会话的全部消息（不截断），按时间正序，供前端回放气泡。
    和 load_history 的区别：那个只取最近 MAX_HISTORY 条喂 LLM，这里要全量。
    """
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.session_id == session_id)
        # 直接用正序 + id 二级排序（同秒稳定），不需要 desc + reversed
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at,   # schema 的 HistoryMessageOut 要求这个字段
        }
        for m in rows
    ]