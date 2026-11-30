from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.knowledge import KnowledgeOut
from app.services import knowledge_service

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

@router.get("", response_model=list[KnowledgeOut])
async def list_knowledge(db: AsyncSession = Depends(get_db)):
    return await knowledge_service.list_knowledge(db)