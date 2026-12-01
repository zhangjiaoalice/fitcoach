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


async def list_knowledge_page(
    db: AsyncSession,
    keyword: str | None = None,
    category: str | None = None,
    cursor: int | None = None,
    size: int = 20,
) -> dict:
    """
    分页查询知识条目（供 GET /knowledge/page 用）。

    参数：
      keyword: 搜索词，匹配 title / source / content（与前端原全字段搜索对齐）
      category: 分类名（营养/训练/健康），来自 app.core.knowledge_category
      cursor: 游标 = 上一页最后一条的 id；首页传 None
      size: 每页条数

    返回：{"items": [...], "has_more": bool, "next_cursor": int|None, "total": int}

    关键设计（必懂，面试可讲）：
      1. 游标分页而非 offset：WHERE id > cursor ORDER BY id LIMIT size+1。
         多取 1 条判断 has_more，不额外 count；id 稳定，插入新数据不会重复/漏项。
      2. 分类过滤必须下推到 SQL，不能在 Python 里用 category_of() 算——
         否则要先捞全表再过滤，分页就白做了。做法：把该分类的关键词拼成
         OR(title ILIKE %kw%)，在数据库层过滤。
      3. total 用 count(*) 单独算（带同样的 keyword/category 条件），供前端显示结果数。
    """
    from sqlalchemy import select, or_, func
    from app.core.knowledge_category import CATEGORY_KEYWORDS

    # ---- 条件组装（TODO 你敲）----
    conditions = []
    # TODO 1: keyword 非空时，加一个 or_(title.ilike(f"%{keyword}%"), source..., content...)
    #         注意 keyword 要先 strip，空串当没有
    # TODO 2: category 合法（在 CATEGORY_KEYWORDS 里）时，取该分类的关键词元组，
    #         拼 or_(Knowledge.title.ilike(f"%{kw}%") for kw in kws) 加进 conditions
    # TODO 3: cursor 非空时，加 Knowledge.id > cursor

    # ---- 分页主查询（TODO 你敲）----
    # TODO 4: select(展示字段).where(*conditions).order_by(Knowledge.id).limit(size + 1)
    # TODO 5: 执行后 rows = result.mappings().all()
    #         has_more = len(rows) > size
    #         items = rows[:size]
    #         next_cursor = items[-1]["id"] if has_more and items else None
    raise NotImplementedError

    # ---- 总数查询（TODO 你敲）----
    # TODO 6: select(func.count(Knowledge.id)).where(*conditions) 算出 total
    #         （复用同一份 conditions，保证 total 和 items 口径一致）

    # ---- 返回（TODO 你敲）----
    # return {"items": items, "has_more": has_more, "next_cursor": next_cursor, "total": total}