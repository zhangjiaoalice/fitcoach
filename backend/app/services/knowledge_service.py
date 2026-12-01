from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession


from app.core.knowledge_category import CATEGORY_KEYWORDS, category_of, category_titles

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
    分页查询知识条目（供 GET /knowledge/page 用）
    参数：
      keyword: 搜索词，匹配 title / source / content（与前端原全字段搜索对齐）
      category: 分类名（营养/训练/健康），来自 app.core.knowledge_category
      cursor: 游标 = 上一页最后一条的 id；首页传 None
      size: 每页条数

    返回：{"items": [...], "has_more": bool, "next_cursor": int|None, "total": int}

    关键设计：
      1. 游标分页而非 offset：WHERE id > cursor ORDER BY id LIMIT size+1。
         多取 1 条判断 has_more，不额外 count；id 稳定，插入新数据不会重复/漏项。
      2. 分类过滤必须下推到 SQL，不能在 Python 里用 category_of() 算——
         否则要先捞全表再过滤，分页就白做了。做法：把该分类的关键词拼成
         OR(title ILIKE %kw%)，在数据库层过滤。
      3. total 用 count(*) 单独算（带同样的 keyword/category 条件），供前端显示结果数。
    """

    # ---- 条件组装----
    filter_conditions = []
    if keyword:
        keyword = keyword.strip()
        # 模糊条件匹配查询
        filter_conditions.append(or_(
            Knowledge.title.ilike(f"%{keyword}%"), 
            Knowledge.source.ilike(f"%{keyword}%"), 
            Knowledge.content.ilike(f"%{keyword}%")
        ))
    # category 合法（在 CATEGORY_KEYWORDS 里）时，取该分类的关键词元组，拼 or_(Knowledge.title.ilike(f"%{kw}%") for kw in kws) 加进 conditions
    if category and category in CATEGORY_KEYWORDS:
        kws = CATEGORY_KEYWORDS[category]
        filter_conditions.append(or_(
            Knowledge.title.ilike(f"%{kw}%") for kw in kws
        ))
    # 翻页条件：过滤条件 + 游标，只影响 “从哪一条开始”
    page_conditions = list(filter_conditions)
    if cursor:
        page_conditions.append(Knowledge.id > cursor)
    # ---- 分页主查询----
    # select(展示字段).where(*conditions).order_by(Knowledge.id).limit(size + 1)
    stmt = select(
        Knowledge.id, Knowledge.title, Knowledge.source,
        Knowledge.content, Knowledge.token_count, Knowledge.created_time
    ).where(*page_conditions).order_by(Knowledge.id).limit(size+1)

    result = await db.execute(stmt)
    rows = result.mappings().all()
    has_more = len(rows) > size
    items = rows[:size]
    next_cursor = items[-1]["id"] if has_more and items else None


    # ---- 总数查询----
    #  select(func.count(Knowledge.id)).where(*conditions) 算出 total
    total_stmt = select(func.count(Knowledge.id)).where(*filter_conditions)
    total_result = await db.execute(total_stmt)
    total = total_result.scalar_one()

    return {"items": items,"has_more": has_more, "next_cursor": next_cursor, "total": total}


async def get_stats(db: AsyncSession) -> dict:
    """
    统计各分类条数
    - 分页过滤必须只能拿一页，必须下推SQL, 否则漏结果
    - stats 本来就要看全量，直接在 python 里按title 算，还能和前端 categoryOf() 共用同一份分类口径
    """
    stmt = select(Knowledge.title)

    result = await db.execute(stmt)
    titles = result.scalars().all()
    counts = {cat: 0 for cat in category_titles()}
    # 遍历title
    for title in titles:
        cat = category_of(title)
        counts[cat] += 1
    return {
        "total": len(titles),
        "categories": counts
    }


async def get_by_id(db: AsyncSession, knowledge_id: int) -> dict | None:
    """
    按id取单条,给详情页直达刷新用
    找不到返回None, 404 交给路由决定
    """
    stmt = select(Knowledge.id, Knowledge.title, Knowledge.source, Knowledge.content, Knowledge.token_count, Knowledge.created_time).where(Knowledge.id == knowledge_id)
    result = await db.execute(stmt)
    row = result.mappings().first()
    return row