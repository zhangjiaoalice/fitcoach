<script setup lang="ts">
/**
 * 计划中心页（v3 精致质感）
 *   - 周指标 + 每日热量预算 + 一周摄入分布 + 七天时间轴
 *   - 当前为占位数据：后端还没有 plans 表 / 接口
 *   - 数据结构与后端 PlannedDay / allocate_daily_intake() 产物对齐：
 *     落库后把 daily_intake_kcal / protein_g / est_kcal 换成接口返回值即可，
 *     页面结构与交互无需改动。
 */
import { computed, ref } from "vue";
import { useRouter } from "vue-router";

const router = useRouter();

type DayType = "push" | "pull" | "squat" | "cardio" | "rest";

interface PlanDay {
  day: string;
  type: DayType;
  title: string;
  tag: string;
  duration_min: number;
  est_kcal: number; // 当日训练消耗估算（MET）
  daily_intake_kcal: number; // 当日可摄入热量（matched 模式产物）
  protein_g: number;
}

// 占位数据：推拉蹲三分化 + 3 次有氧。
// 摄入 = BMR×1.2 基线 - 缺口 + 当日消耗；休息日为 基线 - 缺口（摄入下限）。
const weekPlan: PlanDay[] = [
  { day: "一", type: "push",   title: "推 · 胸肩三头",     tag: "力量", duration_min: 45, est_kcal: 320, daily_intake_kcal: 1820, protein_g: 112 },
  { day: "二", type: "cardio", title: "有氧 · 快走 40min", tag: "有氧", duration_min: 40, est_kcal: 280, daily_intake_kcal: 1780, protein_g: 112 },
  { day: "三", type: "pull",   title: "拉 · 背硬拉二头",   tag: "力量", duration_min: 45, est_kcal: 320, daily_intake_kcal: 1820, protein_g: 112 },
  { day: "四", type: "cardio", title: "有氧 · 快走 40min", tag: "有氧", duration_min: 40, est_kcal: 280, daily_intake_kcal: 1780, protein_g: 112 },
  { day: "五", type: "squat",  title: "蹲 · 臀腿",         tag: "力量", duration_min: 50, est_kcal: 400, daily_intake_kcal: 1900, protein_g: 112 },
  { day: "六", type: "cardio", title: "有氧 · 慢跑 35min", tag: "有氧", duration_min: 35, est_kcal: 280, daily_intake_kcal: 1780, protein_g: 112 },
  { day: "日", type: "rest",   title: "休息 · 完全恢复",   tag: "休息", duration_min: 0,  est_kcal: 0,   daily_intake_kcal: 1500, protein_g: 112 },
];

const selectedIndex = ref(4); // 默认选中蹲日（摄入最高）
const selected = computed(() => weekPlan[selectedIndex.value]);
const restIntake = computed(
  () => weekPlan.find((d) => d.type === "rest")?.daily_intake_kcal ?? 1500
);
const extraIntake = computed(() => selected.value.daily_intake_kcal - restIntake.value);

const INTAKE_MIN = 1500;
const INTAKE_MAX = 1900;
function barHeight(d: PlanDay): number {
  const ratio = (d.daily_intake_kcal - INTAKE_MIN) / (INTAKE_MAX - INTAKE_MIN);
  return Math.round(79 + Math.max(0, Math.min(1, ratio)) * 21);
}

const trainCount = computed(() => weekPlan.filter((d) => d.type !== "rest").length);
const totalMinutes = computed(() =>
  weekPlan.reduce((sum, d) => sum + d.duration_min, 0)
);

function goChat(): void {
  router.push({ name: "chat" });
}
</script>

<template>
  <div class="v3-page">
    <header class="hd">
      <button class="back" @click="router.push({ name: 'me' })">‹</button>
      <h2>计划中心</h2>
      <span class="action" @click="goChat">AI 生成</span>
    </header>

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
        <div class="label">周目标</div>
        <div class="num hl">-0.5<span class="unit">kg</span></div>
      </div>
    </div>

    <div class="intake-card">
      <div class="top">
        <b>每日热量预算</b>
        <span>随训练消耗浮动</span>
      </div>
      <div class="intake-num">{{ selected.daily_intake_kcal.toLocaleString() }}<span class="unit">kcal</span></div>
      <div class="intake-sub">
        周{{ selected.day }} · {{ selected.title }}
        <span v-if="extraIntake > 0" class="extra">比休息日多 {{ extraIntake }} kcal</span>
        <span v-else class="extra">基准摄入日</span>
      </div>
      <div class="protein">蛋白质 {{ selected.protein_g }}g · 训练消耗 {{ selected.est_kcal }} kcal</div>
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
        <span>{{ d.type === 'rest' ? '主动恢复 / 自由安排' : `可摄入 ${d.daily_intake_kcal} kcal` }}</span>
      </div>
      <span
        class="tag"
        :class="{ gray: d.type === 'rest', green: d.type === 'cardio' }"
      >{{ d.tag }}</span>
    </div>

    <button class="outline-btn" @click="goChat">＋ 让 AI 教练调整本周计划</button>
    <p class="note">当前为占位数据 · 摄入热量按 BMR×1.2 基线 + 当日消耗 - 缺口估算，落库后由后端计算层提供。</p>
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
  display: flex; align-items: center; gap: 8px;
  padding: 4px 0 16px; border-bottom: 1px solid var(--v3-border); margin-bottom: 16px;
}
.hd h2 { flex: 1; font-size: 19px; font-weight: 700; letter-spacing: -0.02em; color: var(--v3-text); }
.back { width: 30px; height: 30px; border: none; background: transparent; font-size: 26px; color: var(--v3-text-sub); cursor: pointer; line-height: 1; }
.action { font-size: 13px; color: var(--v3-primary); font-weight: 600; cursor: pointer; }

.week-goal { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 14px; }
.metric { background: var(--v3-surface); border: 1px solid var(--v3-border); border-radius: 14px; padding: 12px 8px; text-align: center; }
.metric .label { font-size: 11px; color: var(--v3-text-light); }
.metric .num { font-size: 19px; font-weight: 700; margin-top: 5px; color: var(--v3-text); }
.metric .num.hl { color: var(--v3-primary); }
.metric .unit { font-size: 11px; color: var(--v3-text-light); font-weight: 400; margin-left: 2px; }

.intake-card { background: var(--v3-surface); border: 1px solid var(--v3-border); border-radius: 16px; padding: 14px 16px; margin-bottom: 12px; }
.intake-card .top { display: flex; align-items: baseline; justify-content: space-between; }
.intake-card .top b { font-size: 13px; font-weight: 600; color: var(--v3-text); }
.intake-card .top span { font-size: 11px; color: var(--v3-text-light); }
.intake-num { font-size: 30px; font-weight: 700; line-height: 1; margin-top: 10px; color: var(--v3-text); }
.intake-num .unit { font-size: 12px; color: var(--v3-text-sub); font-weight: 400; margin-left: 4px; }
.intake-sub { font-size: 12px; color: var(--v3-text-sub); margin-top: 6px; }
.intake-sub .extra { color: var(--v3-primary); margin-left: 6px; font-weight: 600; }
.protein { font-size: 11px; color: var(--v3-text-light); margin-top: 6px; }

.bar-card { background: var(--v3-surface); border: 1px solid var(--v3-border); border-radius: 16px; padding: 14px 12px 12px; margin-bottom: 18px; }
.bar-card > b { font-size: 13px; font-weight: 600; display: block; margin-bottom: 12px; color: var(--v3-text); }
.bar-chart { display: flex; align-items: flex-end; justify-content: space-between; gap: 5px; height: 120px; }
.bar-col { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; cursor: pointer; }
.bar-val { font-size: 10px; color: var(--v3-text-light); margin-bottom: 4px; }
.bar-col.sel .bar-val { color: var(--v3-primary); font-weight: 600; }
.bar { width: 100%; border-radius: 4px 4px 0 0; background: var(--v3-primary-soft); transition: height .2s, background .2s; }
.bar.rest { background: var(--v3-border-strong); }
.bar.sel { background: var(--v3-primary); }
.bar-day { font-size: 11px; color: var(--v3-text-light); margin-top: 6px; }
.bar-col.sel .bar-day { color: var(--v3-primary); font-weight: 600; }

.group-title { font-size: 12px; font-weight: 600; color: var(--v3-text-sub); margin: 0 0 8px 2px; }
.day-row { display: flex; align-items: center; gap: 12px; background: var(--v3-surface); border: 1px solid var(--v3-border); border-radius: 14px; padding: 12px 13px; margin-bottom: 9px; cursor: pointer; }
.day-row.sel { border-color: var(--v3-primary); }
.day-row .dow { width: 34px; height: 34px; border-radius: 10px; background: var(--v3-surface-soft); display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700; color: var(--v3-text-sub); flex-shrink: 0; }
.day-row.active .dow { background: var(--v3-primary-soft); color: var(--v3-primary); }
.day-row .info { flex: 1; min-width: 0; }
.day-row .info b { font-size: 13px; font-weight: 600; display: block; color: var(--v3-text); }
.day-row .info span { font-size: 11px; color: var(--v3-text-light); }
.day-row.rest .info b { color: var(--v3-text-light); font-weight: 400; }
.tag { font-size: 10px; font-weight: 600; padding: 4px 9px; border-radius: 999px; background: var(--v3-primary-soft); color: var(--v3-primary); white-space: nowrap; }
.tag.green { background: var(--v3-success-soft); color: var(--v3-success); }
.tag.gray { background: var(--v3-surface-soft); color: var(--v3-text-light); }

.outline-btn { width: 100%; margin-top: 8px; border: 1px dashed var(--v3-border-strong); border-radius: 14px; padding: 13px; text-align: center; font-size: 13px; color: var(--v3-text-sub); background: var(--v3-surface); cursor: pointer; font-family: inherit; }
.outline-btn:hover { border-color: var(--v3-primary); color: var(--v3-primary); }
.note { font-size: 11px; color: var(--v3-text-light); line-height: 1.6; margin-top: 12px; text-align: center; }
</style>
