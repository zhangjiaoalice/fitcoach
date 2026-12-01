/**
 * 后端 API 的请求 / 响应类型定义。
 * 对应 backend/app/schemas/*.py 里的 Pydantic 模型。
 *
 * 命名约定：
 *   - XxxCreate / XxxUpdate：请求体
 *   - XxxOut：后端返回体
 *   - 小写下划线字段名（与后端一致，不做 camelCase 转换）
 */

// ─────────────────────────────────────────────
// 认证
// ─────────────────────────────────────────────
export interface AuthCredentials {
  email: string;
  password: string;
}

export interface Token {
  access_token: string;
  token_type: string;
}

export interface UserOut {
  id: number;
  email: string;
  created_at: string;
}

// ─────────────────────────────────────────────
// 用户画像 (对应 M2)
// ─────────────────────────────────────────────
export interface ProfileUpsert {
  gender?: string | null;
  age: number;
  height_cm: number;
  current_weight_kg: number;
  target_weight_kg: number;
  activity_level: string;
  training_days_per_week: number;
  diet_preference?: string | null;
  health_notes?: string | null;
  goal_description?: string | null;
}

export interface ProfileOut extends ProfileUpsert {
  id: number;
  user_id: number;
  created_at: string;
}

// ─────────────────────────────────────────────
// 饮食记录 (对应 M3)
// ─────────────────────────────────────────────
export type MealType = "breakfast" | "lunch" | "dinner" | "snack" | string;
export type LogSource = "manual" | "agent";

export interface DietLogCreate {
  log_date: string; // YYYY-MM-DD
  meal_type: MealType;
  food_name: string;
  source: LogSource;
  amount_text?: string | null;
  calories_kcal?: number | null;
  protein_g?: number | null;
  carbs_g?: number | null;
  fat_g?: number | null;
  raw_text?: string | null;
}

export interface DietLogOut extends DietLogCreate {
  id: number;
  user_id: number;
  created_at: string;
}

// ─────────────────────────────────────────────
// 训练记录
// ─────────────────────────────────────────────
export interface WorkoutLogCreate {
  log_date: string;
  workout_type: string;
  duration_min: number;
  intensity?: string | null;
  note?: string | null;
}

export interface WorkoutLogOut extends WorkoutLogCreate {
  id: number;
  user_id: number;
  created_at: string;
}

// ─────────────────────────────────────────────
// 体重记录
// ─────────────────────────────────────────────
export interface WeightLogCreate {
  log_date: string;
  weight_kg: number;
  waist_cm?: number | null;
  note?: string | null;
}

export interface WeightLogOut extends WeightLogCreate {
  id: number;
  user_id: number;
  created_at: string;
}

// ─────────────────────────────────────────────
// Agent 对话 (对应 M4)
// ─────────────────────────────────────────────
export interface AgentToolCall {
  name: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface ChatIn {
  message: string;
  history?: {role: string, content: string}[];
  session_id?: string;
}

export interface ChatOut {
  reply: string;
  iterations: number;
  tool_calls: AgentToolCall[];
}

// ─────────────────────────────────────────────
// Agent 流式对话事件 (对应 M7)
// 与 backend/app/agent/loop.py 里 run_agent_stream yield 的 event 一一对应
// ─────────────────────────────────────────────
export interface StreamDeltaEvent {
  type: "delta";
  content: string;
}

export interface StreamToolStartEvent {
  type: "tool_start";
  name: string;
  arguments: Record<string, unknown>;
}

export interface StreamToolResultEvent {
  type: "tool_result";
  name: string;
  result: Record<string, unknown>;
}

export interface StreamDoneEvent {
  type: "done";
  reply: string;
  iterations: number;
  tool_calls: AgentToolCall[];
}

export interface StreamErrorEvent {
  type: "error";
  message: string;
}

export type AgentStreamEvent =
  | StreamDeltaEvent
  | StreamToolStartEvent
  | StreamToolResultEvent
  | StreamDoneEvent
  | StreamErrorEvent;

// ─────────────────────────────────────────────
// 健身知识库 (对应 knowledge 表，只读)
// ─────────────────────────────────────────────
export interface KnowledgeItem {
  id: number;
  title: string;
  source: string;
  content: string;
  token_count: number | null;
  created_time: string;
}

/** 分页返回体（GET /knowledge/page），对应后端 KnowledgePageOut */
export interface KnowledgePageOut {
  items: KnowledgeItem[];
  has_more: boolean;
  next_cursor: number | null;
  total: number;              // 当前过滤条件下的总数
}

/** 分类计数（GET /knowledge/stats），对应后端 KnowledgeStatsOut */
export interface KnowledgeStatsOut {
  total: number;
  categories: Record<string, number>;   // {"营养":6,"训练":3,"健康":0}
}

// ─────────────────────────────────────────────
// 会话历史回放 (GET /agent/history)
// ─────────────────────────────────────────────
export interface HistoryMessage {
  role: string;
  content: string;
  created_at: string;
}

export interface HistoryOut {
  session_id: string;
  count: number;
  messages: HistoryMessage[];
}

// ─────────────────────────────────────────────
// 计划中心 (GET /plan)
// 与 backend/app/api/routes/plan.py 返回结构对齐
// ─────────────────────────────────────────────
export type DayType = "push" | "pull" | "squat" | "cardio" | "rest";

export interface PlanDayOut {
  day: string;
  type: DayType;
  title: string;
  tag: string;
  duration_min: number;
  est_kcal: number;        // 单次训练消耗估算（由 estimated_kcal 映射）
  daily_intake_kcal: number;
  protein_g: number;
  exercises: string[];
}

export interface PlanOut {
  mode: "flat" | "matched";
  bmr: number;
  intake_baseline: number;
  daily_deficit: number;
  plan_days: number;
  extended: boolean;
  extended_reason: string | null;
  freq_adjusted_reason: string | null;
  safety_notice: string | null;  // 健康备注硬约束（后端从 _safety_notice 改名）
  weekly: PlanDayOut[];
}
