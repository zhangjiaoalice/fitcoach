/**
 * 健身知识库 API（只读）
 *
 * 对应后端 GET /knowledge 系列接口：
 *   - /knowledge          全量列表（保留，兼容旧调用）
 *   - /knowledge/page     游标分页（触底加载用）
 *   - /knowledge/stats    各分类计数（分类 chips 用）
 *   - /knowledge/{id}     单条详情（详情页直达刷新用）
 *
 * 不传 embedding（1024 维向量不往前端送，没必要也浪费带宽）。
 */
import { apiFetch } from "./client";
import type { KnowledgeItem, KnowledgePageOut, KnowledgeStatsOut } from "./types";

export async function listKnowledge(): Promise<KnowledgeItem[]> {
  return await apiFetch<KnowledgeItem[]>("/knowledge");
}

/** 分页查询参数：只传有值的字段，undefined/null 不拼进 URL */
export interface KnowledgePageParams {
  keyword?: string;
  category?: string;
  cursor?: number | null;
  size?: number;
}

export async function listKnowledgePage(
  params: KnowledgePageParams = {},
): Promise<KnowledgePageOut> {
  const qs = new URLSearchParams();
  if (params.keyword) qs.set("keyword", params.keyword);
  if (params.category) qs.set("category", params.category);
  if (params.cursor != null) qs.set("cursor", String(params.cursor));
  if (params.size != null) qs.set("size", String(params.size));
  const query = qs.toString();
  return await apiFetch<KnowledgePageOut>(
    `/knowledge/page${query ? `?${query}` : ""}`,
  );
}

/** 各分类条目数，给分类 chips 显示总数用 */
export async function getKnowledgeStats(): Promise<KnowledgeStatsOut> {
  return await apiFetch<KnowledgeStatsOut>("/knowledge/stats");
}

/** 按 id 取单条，给详情页直达刷新用 */
export async function getKnowledgeById(id: number): Promise<KnowledgeItem> {
  return await apiFetch<KnowledgeItem>(`/knowledge/${id}`);
}
