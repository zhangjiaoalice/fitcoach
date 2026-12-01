"""
知识库分类规则 —— 唯一真相

背景：
  分类原本是前端 KnowledgeView.categoryOf() 用正则按 title 判断的。
  分页后过滤要下推到后端（否则前端只过滤一页会漏结果），stats 计数也要按分类算。
  如果前端一套、后端一套，规则迟早漂移（之前"硬拉被归到营养"就是分类口径不一致的坑）。
  所以把规则收拢到这里：关键词表 + 纯函数，service 和 stats 都从这读。

设计：
  - 只用 title 判断，不掺 content（content 里一句"热量缺口"会把训练段带偏）
  - 兜底分类 DEFAULT_CATEGORY，保证任何 title 都能落到一个分类
"""
from typing import Iterable

# 分类关键词表：顺序 = 匹配优先级（先命中谁就归谁）
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "营养": ("蛋白", "碳水", "脂肪", "营养", "膳食", "饮食", "热量", "卡路里", "断食"),
    "训练": ("训练", "卧推", "深蹲", "硬拉", "力量", "有氧", "拉伸", "肌肉", "运动", "组数"),
    "健康": ("健康", "疾病", "损伤", "安全", "禁忌", "不适"),
}

DEFAULT_CATEGORY = "营养"


def category_of(title: str) -> str:
    """按标题判分类:遍历 CATEGORY_KEYWORDS，命中任一关键词就返回该分类名，都不命中返回 DEFAULT_CATEGORY。"""
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(kw in title for kw in kws):
            return cat
    return DEFAULT_CATEGORY


def category_titles() -> Iterable[str]:
    """返回所有合法分类名（给 stats 接口初始化计数用）:  直接返回 CATEGORY_KEYWORDS 的 keys。"""
    return CATEGORY_KEYWORDS.keys()
