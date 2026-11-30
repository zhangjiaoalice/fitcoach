<script setup lang="ts">
/**
 * 计划中心页（v3 精致质感）
 *   - 周指标 + 一周七天时间轴
 *   - 当前为占位数据：后端还没有 plans 表 / 接口
 *   - 后续落库路线：Agent 生成计划 → 结构化写 plans 表 → 前端读真实数据
 */
import { computed } from "vue";
import { useRouter } from "vue-router";

const router = useRouter();

// 占位数据：沿用 mock.ts 里 chatThread 的周计划结构，补齐七天
const weekPlan: { day: string; title: string; tag: string; kind: "train" | "rest" }[] = [
  { day: "一", title: "力量训练 · 下肢核心", tag: "力量", kind: "train" },
  { day: "二", title: "休息日", tag: "休息", kind: "rest" },
  { day: "三", title: "有氧 · 慢跑 30min", tag: "有氧", kind: "train" },
  { day: "四", title: "休息日", tag: "休息", kind: "rest" },
  { day: "五", title: "力量训练 · 上肢", tag: "力量", kind: "train" },
  { day: "六", title: "瑜伽 · 拉伸 20min", tag: "恢复", kind: "train" },
  { day: "日", title: "休息日", tag: "休息", kind: "rest" },
];

const trainCount = computed(() => weekPlan.filter((d) => d.kind === "train").length);

// 总时长：从标题里抠 "XXmin"，抠不到按 45min 估算（占位逻辑）
const totalMinutes = computed(() =>
  weekPlan.reduce((sum, d) => {
    if (d.kind === "rest") return sum;
    const m = d.title.match(/(\d+)\s*min/);
    return sum + (m ? Number(m[1]) : 45);
  }, 0)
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

    <p class="group-title">本周安排</p>
    <div
      v-for="d in weekPlan"
      :key="d.day"
      class="day-row"
      :class="{ active: d.kind === 'train', rest: d.kind === 'rest' }"
    >
      <div class="dow">{{ d.day }}</div>
      <div class="info">
        <b>{{ d.title }}</b>
        <span>{{ d.kind === 'rest' ? '主动恢复 / 自由安排' : '按计划执行' }}</span>
      </div>
      <span class="tag" :class="{ gray: d.kind === 'rest', green: d.tag === '有氧' || d.tag === '恢复' }">{{ d.tag }}</span>
    </div>

    <button class="outline-btn" @click="goChat">＋ 让 AI 教练调整本周计划</button>
    <p class="note">当前为占位数据 · 后续接 plans 表落库：Agent 生成计划 → 结构化存储 → 前端读取真实数据。</p>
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

.week-goal { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 18px; }
.metric { background: var(--v3-surface); border: 1px solid var(--v3-border); border-radius: 14px; padding: 12px 8px; text-align: center; }
.metric .label { font-size: 11px; color: var(--v3-text-light); }
.metric .num { font-size: 19px; font-weight: 700; margin-top: 5px; color: var(--v3-text); }
.metric .num.hl { color: var(--v3-primary); }
.metric .unit { font-size: 11px; color: var(--v3-text-light); font-weight: 400; margin-left: 2px; }

.group-title { font-size: 12px; font-weight: 600; color: var(--v3-text-sub); margin: 0 0 8px 2px; }
.day-row { display: flex; align-items: center; gap: 12px; background: var(--v3-surface); border: 1px solid var(--v3-border); border-radius: 14px; padding: 12px 13px; margin-bottom: 9px; }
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
