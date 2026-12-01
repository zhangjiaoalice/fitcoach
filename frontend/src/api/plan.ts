/**
 * 计划中心 API
 * GET /plan?mode=flat|matched
 *
 * 后端读当前用户画像实时计算，不落库、不调 LLM。
 * 返回结构与 Agent 的 generate_plan 工具一致（单一真相）。
 */
import { apiFetch } from "./client";
import type { PlanOut } from "./types";

export async function getPlan(mode: "flat" | "matched" = "flat"): Promise<PlanOut> {
  return apiFetch<PlanOut>(`/plan?mode=${encodeURIComponent(mode)}`);
}
