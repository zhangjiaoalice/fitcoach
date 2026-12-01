from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.knowledge import KnowledgeOut, KnowledgePageOut
from app.services import knowledge_service

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

@router.get("", response_model=list[KnowledgeOut])
async def list_knowledge(db: AsyncSession = Depends(get_db)):
    return await knowledge_service.list_knowledge(db)


@router.get("/page", response_model=KnowledgePageOut)
async def list_knowledge_page(
    keyword: str | None = None,
    category: str | None = None,
    cursor: int | None = None,
    size: int = Query(20, ge=1, le=50),  # 限制每页 1-50，防止一次拉太多
    db: AsyncSession = Depends(get_db),
):
    """
    分页查询。前端触底加载时调这个：
      首页：GET /knowledge/page?size=20
      下一页：GET /knowledge/page?size=20&cursor=<上页 next_cursor>
      带搜索：追加 &keyword=蛋白
      带分类：追加 &category=训练
    """
    return await knowledge_service.list_knowledge_page(
        db, keyword=keyword, category=category, cursor=cursor, size=size
    )