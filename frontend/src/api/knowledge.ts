/**
 * 健身知识库 API（只读）
 *
 * 对应后端 GET /knowledge，返回 knowledge 表的条目。
 * 不传 embedding（1024 维向量不往前端送，没必要也浪费带宽）。
 */
import { apiFetch } from "./client";
import type { KnowledgeItem } from "./types";

export async function listKnowledge(): Promise<KnowledgeItem[]> {
  return await apiFetch<KnowledgeItem[]>("/knowledge");
}
