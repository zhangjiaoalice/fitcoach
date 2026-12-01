"""
计划中心接口：GET /plan

设计要点：
  - 直接复用 generate_plan 工具的 _handler（读画像 -> 调纯函数 -> 组装返回），
    保证 HTTP 接口和 Agent 工具返回"同一份计划结构"，单一真相。
  - 不落库、不调 LLM：计划是确定性计算，读画像实时算即可。
  - 业务错误（无画像 / 低 BMR）转成 HTTP 422，交给前端 catch 显示。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.agent.tools.base import AgentContext
from app.agent.tools.generate_plan import _handler as build_plan

router = APIRouter(prefix="/plan", tags=["plan"])


@router.get("")
async def get_plan(
    mode: str = "flat",
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """读当前用户画像，生成训练 + 饮食计划。mode: flat(默认) / matched。"""
    ctx = AgentContext(db=db, current_user=current_user)
    result = await build_plan({"mode": mode}, ctx)
    if "error" in result:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=result["error"],
        )
    # 注意：FastAPI 的 jsonable_encoder 会丢弃 "_" 开头的字段（视为私有属性）。
    # 工具路径下 LLM 能收到 _safety_notice，但走 HTTP 会被吞掉，这里显式改成安全字段名。
    if "_safety_notice" in result:
        result["safety_notice"] = result.pop("_safety_notice")
    return result
