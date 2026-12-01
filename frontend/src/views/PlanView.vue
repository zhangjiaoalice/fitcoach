<script setup lang="ts">
/**
 * 计划中心页（v3 精致质感）
 *   - 周指标 + 每日热量预算 + 一周摄入分布 + 七天时间轴
 *   - 真实数据：GET /plan 读画像实时计算（与 Agent 的 generate_plan 工具同一套计算层）
 *   - 默认 flat（每天固定摄入、周期短），可切 matched（训练日多吃、周期长）精细化方案
 */
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { getPlan } from "../api/plan";
import type { PlanDayOut, PlanOut } from "../api/types";

const router = useRouter();

const mode = ref<"flat" | "matched">("flat");
const plan = ref<PlanOut | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const selectedIndex = ref(0);

async function load(): Promise<void> {
  loading.value = true;
  error.value = null;
  try {
    plan.value = await getPlan(mode.value);
    // flat 每天摄入相同，默认选第一个训练日；matched 默认选摄入最高日（蹲日）
    const days = plan.value.weekly;
    if (mode.value === "matched") {
      let best = 0;
      days.forEach((d, i) => {
        if (d.daily_intake_kcal > days[best].daily_intake_kcal) best = i;
      });
      selectedIndex.value = best;
    } else {
      selectedIndex.value = Math.max(
        0,
        days.findIndex((d) => d.type !== "rest")
      );
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载计划失败";
    plan.value = null;
  } finally {
    loading.value = false;
  }
}

async function switchMode(m: "flat" | "matched"): Promise<void> {
  if (m === mode.value) return;
  mode.value = m;
  await load();
}

onMounted(load);

const weekPlan = computed<PlanDayOut[]>(() => plan.value?.weekly ?? []);
const selected = computed<PlanDayOut | null>(
  () => weekPlan.value[selectedIndex.value] ?? null
);
const restIntake = computed(
  () => weekPlan.value.find((d) => d.type === "rest")?.daily_intake_kcal ?? 0
);
const extraIntake = computed(() =>
  selected.value ? selected.value.daily_intake_kcal - restIntake.value : 0
);

// 柱状图高度按真实摄入范围归一（flat 模式下全相等 → 等高，符合"每日固定"语义）
const intakeMin = computed(() =>
  weekPlan.value.length
    ? Math.min(...weekPlan.value.map((d) => d.daily_intake_kcal))
    : 0
);
const intakeMax = computed(() =>
  weekPlan.value.length
    ? Math.max(...weekPlan.value.map((d) => d.daily_intake_kcal))
    : 0
);
function barHeight(d: PlanDayOut): number {
  const span = intakeMax.value - intakeMin.value;
  if (span <= 0) return 100;
  const ratio = (d.daily_intake_kcal - intakeMin.value) / span;
  return Math.round(79 + ratio * 21);
}

const trainCount = computed(
  () => weekPlan.value.filter((d) => d.type !== "rest").length
);
const totalMinutes = computed(() =>
  weekPlan.value.reduce((sum, d) => sum + d.duration_min, 0)
);

function goChat(): void {
  // 带 toolKey=plan 跳聊天页，ChatView 会据此弹起"生成计划"弹层并预填提示词
  router.push({ name: "chat", query: { toolKey: "plan" } });
}
</script>

<template>
  <div class="v3-page">
    <header class="hd">
      <button class="back" @click="router.push({ name: 'me' })">‹</button>
      <h2>计划中心</h2>
      <span class="action" @click="goChat">AI 生成</span>
    </header>

    <!-- 模式切换：flat 默认 / matched 精细化 -->
    <div class="mode-switch">
      <button :class="{ on: mode === 'flat' }" @click="switchMode('flat')">
        标准方案
      </button>
      <button
        :class="{ on: mode === 'matched' }"
        @click="switchMode('matched')"
      >
        精细方案
      </button>
    </div>

    <!-- 加载态 -->
    <div v-if="loading" class="state">正在生成你的专属计划…</div>

    <!-- 错误态（如未完善画像） -->
    <div v-else-if="error" class="state err">
      <div class="err-icon">!</div>
      <p>{{ error }}</p>
      <button class="outline-btn" @click="router.push({ name: 'profile' })">
        去完善个人画像
      </button>
    </div>

    <template v-else-if="plan && selected">
      <div class="week-goal">
        <div class="metric">
          <div class="label">本周训练</div>
          <div class="num">{{ trainCount }}<span class="unit">次</span></div>
        </div>
        <div class="metric">
          <div class="label">总时长</div>
          <div class="num">{{ totalMinutes }}<span class="unit">min</span></div>
        </div>
        <div class="metric">
          <div class="label">达成周期</div>
          <div class="num hl">
            {{ Math.ceil(plan.plan_days / 7) }}<span class="unit">周</span>
          </div>
        </div>
      </div>

      <!-- 延长周期 / 频率调整说明 -->
      <div
        v-if="plan.extended_reason || plan.freq_adjusted_reason"
        class="plan-note"
      >
        {{ plan.extended_reason || plan.freq_adjusted_reason }}
      </div>

      <div class="intake-card">
        <div class="top">
          <b>每日热量预算</b>
          <span>{{ mode === "flat" ? "每日固定摄入" : "随训练消耗浮动" }}</span>
        </div>
        <div class="intake-num">
          {{ selected.daily_intake_kcal.toLocaleString()
          }}<span class="unit">kcal</span>
        </div>
        <div class="intake-sub">
          周{{ selected.day }} · {{ selected.title }}
          <span v-if="extraIntake > 0" class="extra"
            >比休息日多 {{ extraIntake }} kcal</span
          >
          <span v-else class="extra">基准摄入日</span>
        </div>
        <div class="protein">
          蛋白质 {{ selected.protein_g }}g · 训练消耗
          {{ selected.est_kcal }} kcal
        </div>
      </div>

      <div class="bar-card">
        <b>一周摄入分布</b>
        <div class="bar-chart">
          <div
            v-for="(d, i) in weekPlan"
            :key="d.day"
            class="bar-col"
            :class="{ sel: i === selectedIndex }"
            @click="selectedIndex = i"
          >
            <div class="bar-val">{{ d.daily_intake_kcal }}</div>
            <div
              class="bar"
              :class="{ sel: i === selectedIndex, rest: d.type === 'rest' }"
              :style="{ height: barHeight(d) + 'px' }"
            ></div>
            <div class="bar-day">{{ d.day }}</div>
          </div>
        </div>
      </div>

      <p class="group-title">本周安排</p>
      <div
        v-for="(d, i) in weekPlan"
        :key="d.day"
        class="day-row"
        :class="{
          active: d.type !== 'rest',
          rest: d.type === 'rest',
          sel: i === selectedIndex,
        }"
        @click="selectedIndex = i"
      >
        <div class="dow">{{ d.day }}</div>
        <div class="info">
          <b>{{ d.title }}</b>
          <span>{{
            d.type === "rest"
              ? "主动恢复 / 自由安排"
              : `可摄入 ${d.daily_intake_kcal} kcal`
          }}</span>
        </div>
        <span
          class="tag"
          :class="{ gray: d.type === 'rest', green: d.type === 'cardio' }"
          >{{ d.tag }}</span
        >
      </div>

      <!-- 健康备注硬约束：有就显示 -->
      <div v-if="plan.safety_notice" class="safety-banner">
        {{ plan.safety_notice }}
      </div>

      <button class="outline-btn" @click="goChat">
        ＋ 让 AI 教练调整本周计划
      </button>
      <p class="note">
        基础代谢 {{ plan.bmr.toLocaleString() }} kcal · 日均缺口
        {{ plan.daily_deficit }} kcal · 预计 {{ plan.plan_days }} 天达成目标 ·
        数据由你的画像实时计算
      </p>
    </template>
  </div>
</template>

<style scoped>
.v3-page {
  min-height: calc(100vh - 30px);
  margin: 0 -18px;
  padding: 16px 18px 24px;
  background: var(--v3-bg);
}
.hd {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0 16px;
  border-bottom: 1px solid var(--v3-border);
  margin-bottom: 16px;
}
.hd h2 {
  flex: 1;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--v3-text);
}
.back {
  width: 30px;
  height: 30px;
  border: none;
  background: transparent;
  font-size: 26px;
  color: var(--v3-text-sub);
  cursor: pointer;
  line-height: 1;
}
.action {
  font-size: 13px;
  color: var(--v3-primary);
  font-weight: 600;
  cursor: pointer;
}

.week-goal {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 14px;
}
.metric {
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 14px;
  padding: 12px 8px;
  text-align: center;
}
.metric .label {
  font-size: 11px;
  color: var(--v3-text-light);
}
.metric .num {
  font-size: 19px;
  font-weight: 700;
  margin-top: 5px;
  color: var(--v3-text);
}
.metric .num.hl {
  color: var(--v3-primary);
}
.metric .unit {
  font-size: 11px;
  color: var(--v3-text-light);
  font-weight: 400;
  margin-left: 2px;
}

.intake-card {
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 16px;
  padding: 14px 16px;
  margin-bottom: 12px;
}
.intake-card .top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}
.intake-card .top b {
  font-size: 13px;
  font-weight: 600;
  color: var(--v3-text);
}
.intake-card .top span {
  font-size: 11px;
  color: var(--v3-text-light);
}
.intake-num {
  font-size: 30px;
  font-weight: 700;
  line-height: 1;
  margin-top: 10px;
  color: var(--v3-text);
}
.intake-num .unit {
  font-size: 12px;
  color: var(--v3-text-sub);
  font-weight: 400;
  margin-left: 4px;
}
.intake-sub {
  font-size: 12px;
  color: var(--v3-text-sub);
  margin-top: 6px;
}
.intake-sub .extra {
  color: var(--v3-primary);
  margin-left: 6px;
  font-weight: 600;
}
.protein {
  font-size: 11px;
  color: var(--v3-text-light);
  margin-top: 6px;
}

.bar-card {
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 16px;
  padding: 14px 12px 12px;
  margin-bottom: 18px;
}
.bar-card > b {
  font-size: 13px;
  font-weight: 600;
  display: block;
  margin-bottom: 12px;
  color: var(--v3-text);
}
.bar-chart {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 5px;
  height: 120px;
}
.bar-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  height: 100%;
  cursor: pointer;
}
.bar-val {
  font-size: 10px;
  color: var(--v3-text-light);
  margin-bottom: 4px;
}
.bar-col.sel .bar-val {
  color: var(--v3-primary);
  font-weight: 600;
}
.bar {
  width: 100%;
  border-radius: 4px 4px 0 0;
  background: var(--v3-primary-soft);
  transition: height 0.2s, background 0.2s;
}
.bar.rest {
  background: var(--v3-border-strong);
}
.bar.sel {
  background: var(--v3-primary);
}
.bar-day {
  font-size: 11px;
  color: var(--v3-text-light);
  margin-top: 6px;
}
.bar-col.sel .bar-day {
  color: var(--v3-primary);
  font-weight: 600;
}

.group-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--v3-text-sub);
  margin: 0 0 8px 2px;
}
.day-row {
  display: flex;
  align-items: center;
  gap: 12px;
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 14px;
  padding: 12px 13px;
  margin-bottom: 9px;
  cursor: pointer;
}
.day-row.sel {
  border-color: var(--v3-primary);
}
.day-row .dow {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--v3-surface-soft);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 700;
  color: var(--v3-text-sub);
  flex-shrink: 0;
}
.day-row.active .dow {
  background: var(--v3-primary-soft);
  color: var(--v3-primary);
}
.day-row .info {
  flex: 1;
  min-width: 0;
}
.day-row .info b {
  font-size: 13px;
  font-weight: 600;
  display: block;
  color: var(--v3-text);
}
.day-row .info span {
  font-size: 11px;
  color: var(--v3-text-light);
}
.day-row.rest .info b {
  color: var(--v3-text-light);
  font-weight: 400;
}
.tag {
  font-size: 10px;
  font-weight: 600;
  padding: 4px 9px;
  border-radius: 999px;
  background: var(--v3-primary-soft);
  color: var(--v3-primary);
  white-space: nowrap;
}
.tag.green {
  background: var(--v3-success-soft);
  color: var(--v3-success);
}
.tag.gray {
  background: var(--v3-surface-soft);
  color: var(--v3-text-light);
}

.outline-btn {
  width: 100%;
  margin-top: 8px;
  border: 1px dashed var(--v3-border-strong);
  border-radius: 14px;
  padding: 13px;
  text-align: center;
  font-size: 13px;
  color: var(--v3-text-sub);
  background: var(--v3-surface);
  cursor: pointer;
  font-family: inherit;
}
.outline-btn:hover {
  border-color: var(--v3-primary);
  color: var(--v3-primary);
}
.note {
  font-size: 11px;
  color: var(--v3-text-light);
  line-height: 1.6;
  margin-top: 12px;
  text-align: center;
  padding-bottom: 60px;
}

/* 模式切换 */
.mode-switch {
  display: flex;
  gap: 6px;
  background: var(--v3-surface-soft);
  border-radius: 12px;
  padding: 4px;
  margin-bottom: 14px;
}
.mode-switch button {
  flex: 1;
  border: none;
  background: transparent;
  border-radius: 9px;
  padding: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--v3-text-light);
  cursor: pointer;
  font-family: inherit;
}
.mode-switch button.on {
  background: var(--v3-surface);
  color: var(--v3-primary);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}

/* 加载 / 错误态 */
.state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 320px;
  color: var(--v3-text-light);
  font-size: 13px;
  text-align: center;
  padding: 20px;
}
.state.err .err-icon {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: var(--v3-primary-soft);
  color: var(--v3-primary);
  font-size: 22px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}
.state.err .outline-btn {
  width: auto;
  padding: 10px 20px;
  margin-top: 4px;
}

/* 延长周期 / 频率调整说明 */
.plan-note {
  font-size: 11px;
  color: var(--v3-text-sub);
  background: var(--v3-primary-soft);
  border-radius: 10px;
  padding: 9px 12px;
  margin-bottom: 12px;
  line-height: 1.5;
}

/* 健康备注硬约束横幅 */
.safety-banner {
  font-size: 11px;
  color: #a16207;
  background: #fef9c3;
  border: 1px solid #fde68a;
  border-radius: 10px;
  padding: 9px 12px;
  margin: 12px 0;
  line-height: 1.5;
}
</style>
