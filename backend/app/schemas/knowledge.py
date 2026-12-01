"""
健身知识库 schema （只读）
对应前端 api/types.ts 的 knowledgeItem
注意：不暴露 embedding（1024维向量），只返回展示字段
"""
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class KnowledgeOut(BaseModel):
    # ConfigDict - 返回一个dict， from_attributes - 允许pydantic模型从对象的属性（非字典键）中读取字段值
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    source: str
    content: str
    token_count: int | None = None
    created_time: datetime


class KnowledgePageOut(BaseModel):
    """分页返回体：条目 + 游标分页元信息。"""
    items: list[KnowledgeOut]
    has_more: bool          # 是否还有下一页
    next_cursor: int | None # 下一页游标（最后一条的 id）；has_more=False 时为 None
    total: int              # 当前过滤条件下的总数（供前端显示"结果 N 条"）