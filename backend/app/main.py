"""
fastapi 应用入口
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.routes import auth, profile, diet_log, workout_log, weight_log, agent, record, knowledge, plan


# 应用生命周期管理
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("[Fitcoach] 应用启动")
    yield
    print("[Fitcoach] 应用关闭")

app = FastAPI(
    title="FitCoach Agent API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS: 允许前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 访问根路径，返回服务器信息
@app.get("/")
async def root():
    return {"service": "FitCoach Agent API", "status": "ok"}

# 接口健康检查
@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    resp = await db.execute(text("SELECT 1"))
    if resp.fetchone():
        return {"status": "ok", "db": "connected"}
    else:
        return {"status": "error", "db": "disconnected"}

# 挂载认证路由： /auth/register 
app.include_router(auth.router)
# 挂载用户画像路由： /profile
app.include_router(profile.router)
# 挂载饮食日志路由： /diet-logs
app.include_router(diet_log.router)
# 挂载训练日志路由 /workout-logs
app.include_router(workout_log.router)
# 挂载体重日志路由 /weight-logs
app.include_router(weight_log.router)
# 挂载agent路由 /agent
app.include_router(agent.router)

# 挂载记录路由 /record
app.include_router(record.router)

# 挂载知识库查询路由 /knowledge
app.include_router(knowledge.router)

# 挂载计划中心路由 /plan
app.include_router(plan.router)