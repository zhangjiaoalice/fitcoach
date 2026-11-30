from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import Knowledge

async def list_knowledge(db: AsyncSession) -> list[dict]:
    """
    查询全部知识条目，按id升序（前端按source分组，顺序稳定即可）
    """
    stmt = (
        select(
            Knowledge.id, Knowledge.title, Knowledge.source,
            Knowledge.content, Knowledge.token_count, Knowledge.created_time,
        )
        .order_by(Knowledge.id)
    )

    result = await db.execute(stmt)
    # mappings().all() 返回 dict 列表
    return result.mappings().all()