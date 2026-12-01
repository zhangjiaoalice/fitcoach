<script setup lang="ts">
/**
 * 个人画像页（v3 精致质感）
 *   - 查看态：头像 + 体重三指标 + 三组资料卡
 *   - 编辑态：就地表单，保存走 upsertProfile
 *   - 数据来自 /profile，与 Onboarding 共用同一套字段
 */
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { getProfile, upsertProfile } from "../api/profile";
import type { ProfileOut, ProfileUpsert } from "../api/types";

const router = useRouter();

const loading = ref(true);
const errorMsg = ref<string | null>(null);
const profile = ref<ProfileOut | null>(null);
const editing = ref(false);
const saving = ref(false);

// 编辑表单（对齐 ProfileUpsert 字段）
const form = ref<ProfileUpsert>({
  gender: "female",
  age: 28,
  height_cm: 165,
  current_weight_kg: 68.5,
  target_weight_kg: 60,
  activity_level: "medium",
  training_days_per_week: 3,
  diet_preference: "均衡",
  health_notes: "",
  goal_description: "",
});

const GENDER_LABEL: Record<string, string> = { female: "女", male: "男" };
const ACTIVITY_LABEL: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
};

async function load(): Promise<void> {
  loading.value = true;
  errorMsg.value = null;
  try {
    profile.value = await getProfile();
  } catch (e: unknown) {
    errorMsg.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

function startEdit(): void {
  const p = profile.value;
  if (!p) return;
  form.value = {
    gender: p.gender ?? "female",
    age: p.age,
    height_cm: p.height_cm,
    current_weight_kg: p.current_weight_kg,
    target_weight_kg: p.target_weight_kg,
    activity_level: p.activity_level,
    training_days_per_week: p.training_days_per_week,
    diet_preference: p.diet_preference ?? "",
    health_notes: p.health_notes ?? "",
    goal_description: p.goal_description ?? "",
  };
  editing.value = true;
}

async function save(): Promise<void> {
  saving.value = true;
  errorMsg.value = null;
  try {
    profile.value = await upsertProfile(form.value);
    editing.value = false;
  } catch (e: unknown) {
    errorMsg.value = e instanceof Error ? e.message : "保存失败";
  } finally {
    saving.value = false;
  }
}

// 体重差：目标 - 当前，可能为负（增肌场景），保留 1 位小数
const weightGap = computed(() => {
  const p = profile.value;
  if (!p) return 0;
  return Math.abs(p.target_weight_kg - p.current_weight_kg).toFixed(1);
});

// 减脂天数：从画像创建时间算，纯前端展示，不涉及后端字段
const dayCount = computed(() => {
  const p = profile.value;
  if (!p) return 0;
  const created = new Date(p.created_at);
  const days = Math.floor((Date.now() - created.getTime()) / 86400000) + 1;
  return Math.max(1, days);
});

onMounted(load);
</script>

<template>
  <div class="v3-page">
    <!-- 顶栏 -->
    <header class="hd">
      <button class="back" @click="router.push({ name: 'me' })">‹</button>
      <h2>{{ editing ? "编辑画像" : "个人画像" }}</h2>
      <span v-if="!editing" class="action" @click="startEdit">编辑</span>
      <span v-else class="action muted" @click="editing = false">取消</span>
    </header>

    <div v-if="loading" class="hint">加载中…</div>
    <div v-else-if="errorMsg && !profile" class="hint error" @click="load">
      {{ errorMsg }}，点击重试
    </div>

    <!-- ========== 查看态 ========== -->
    <template v-else-if="profile && !editing">
      <div class="profile-row">
        <div class="avatar">M</div>
        <div class="meta">
          <b>Momo</b>
          <span>减脂第 {{ dayCount }} 天 · Lv.5</span>
        </div>
        <span class="pill">减脂中</span>
      </div>

      <div class="metrics">
        <div class="metric">
          <div class="label">当前体重</div>
          <div class="num">
            {{ profile.current_weight_kg }}<span class="unit">kg</span>
          </div>
        </div>
        <div class="metric">
          <div class="label">目标体重</div>
          <div class="num">
            {{ profile.target_weight_kg }}<span class="unit">kg</span>
          </div>
        </div>
        <div class="metric">
          <div class="label">还差</div>
          <div class="num hl">{{ weightGap }}<span class="unit">kg</span></div>
        </div>
      </div>

      <p class="group-title">基础资料</p>
      <div class="list-card">
        <div class="kv">
          <span class="k">性别 / 年龄</span
          ><span class="v"
            >{{ GENDER_LABEL[profile.gender ?? ""] ?? "—" }} ·
            {{ profile.age }}</span
          >
        </div>
        <div class="kv">
          <span class="k">身高</span
          ><span class="v">{{ profile.height_cm }} cm</span>
        </div>
      </div>

      <p class="group-title">训练与目标</p>
      <div class="list-card">
        <div class="kv">
          <span class="k">活动水平</span
          ><span class="v">{{
            ACTIVITY_LABEL[profile.activity_level] ?? profile.activity_level
          }}</span>
        </div>
        <div class="kv">
          <span class="k">每周训练</span
          ><span class="v">{{ profile.training_days_per_week }} 天</span>
        </div>
        <div class="kv">
          <span class="k">目标描述</span
          ><span class="v">{{ profile.goal_description || "—" }}</span>
        </div>
      </div>

      <p class="group-title">饮食与健康</p>
      <div class="list-card">
        <div class="kv">
          <span class="k">饮食偏好</span
          ><span class="v">{{ profile.diet_preference || "—" }}</span>
        </div>
        <div class="kv">
          <span class="k">健康备注</span
          ><span class="v">{{ profile.health_notes || "无" }}</span>
        </div>
      </div>
      <p class="note">
        健康备注会作为安全约束注入 AI 教练，设置后教练会据此规避风险动作。
      </p>
    </template>

    <!-- ========== 编辑态 ========== -->
    <template v-else-if="profile">
      <div class="field">
        <span class="lab">性别</span>
        <div class="seg">
          <span
            :class="{ on: form.gender === 'female' }"
            @click="form.gender = 'female'"
            >女</span
          >
          <span
            :class="{ on: form.gender === 'male' }"
            @click="form.gender = 'male'"
            >男</span
          >
        </div>
      </div>
      <div class="field">
        <span class="lab">年龄</span>
        <input class="input" type="number" v-model.number="form.age" />
      </div>
      <div class="field">
        <span class="lab">身高 / 当前体重 (cm / kg)</span>
        <div class="row2">
          <input class="input" type="number" v-model.number="form.height_cm" />
          <input
            class="input"
            type="number"
            step="0.1"
            v-model.number="form.current_weight_kg"
          />
        </div>
      </div>
      <div class="field">
        <span class="lab">目标体重 (kg)</span>
        <input
          class="input"
          type="number"
          step="0.1"
          v-model.number="form.target_weight_kg"
        />
      </div>
      <div class="field">
        <span class="lab">活动水平</span>
        <div class="seg">
          <span
            :class="{ on: form.activity_level === 'low' }"
            @click="form.activity_level = 'low'"
            >低</span
          >
          <span
            :class="{ on: form.activity_level === 'medium' }"
            @click="form.activity_level = 'medium'"
            >中</span
          >
          <span
            :class="{ on: form.activity_level === 'high' }"
            @click="form.activity_level = 'high'"
            >高</span
          >
        </div>
      </div>
      <div class="field">
        <span class="lab">每周训练天数</span>
        <div class="daypick">
          <span
            v-for="d in 7"
            :key="d"
            :class="{ on: form.training_days_per_week === d }"
            @click="form.training_days_per_week = d"
            >{{ d }}</span
          >
        </div>
      </div>
      <div class="field">
        <span class="lab">饮食偏好</span>
        <input
          class="input"
          v-model="form.diet_preference"
          placeholder="例：高蛋白、低碳水"
        />
      </div>
      <div class="field">
        <span class="lab">目标描述</span>
        <input
          class="input"
          v-model="form.goal_description"
          placeholder="例：三个月减到 60kg"
        />
      </div>
      <div class="field">
        <span class="lab">健康备注（会注入 Agent 安全约束）</span>
        <input
          class="input"
          v-model="form.health_notes"
          placeholder="例：膝盖旧伤，避免深蹲"
        />
      </div>
      <div v-if="errorMsg" class="hint error">{{ errorMsg }}</div>
      <button class="btn-primary" :disabled="saving" @click="save">
        {{ saving ? "保存中…" : "保存修改" }}
      </button>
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
.action.muted {
  color: var(--v3-text-light);
}

.profile-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0 18px;
}
.avatar {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background: var(--v3-primary-soft);
  color: var(--v3-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  font-weight: 700;
  flex-shrink: 0;
  border: 2px solid var(--v3-surface);
  box-shadow: 0 0 0 1px var(--v3-border);
}
.profile-row .meta {
  flex: 1;
}
.profile-row .meta b {
  font-size: 15px;
  font-weight: 700;
  display: block;
  color: var(--v3-text);
}
.profile-row .meta span {
  font-size: 12px;
  color: var(--v3-text-light);
}
.pill {
  font-size: 11px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--v3-success-soft);
  color: var(--v3-success);
  white-space: nowrap;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 20px;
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
  font-size: 21px;
  font-weight: 700;
  margin-top: 5px;
  letter-spacing: -0.02em;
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

.group-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--v3-text-sub);
  margin: 0 0 8px 2px;
}
.list-card {
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 14px;
  overflow: hidden;
  margin-bottom: 16px;
}
.kv {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 11px 13px;
  font-size: 13px;
  border-bottom: 1px solid var(--v3-border);
  gap: 12px;
}
.kv:last-child {
  border-bottom: none;
}
.kv .k {
  color: var(--v3-text-sub);
  flex-shrink: 0;
}
.kv .v {
  font-weight: 600;
  color: var(--v3-text);
  text-align: right;
}
.note {
  font-size: 11px;
  color: var(--v3-text-light);
  line-height: 1.6;
  margin-top: 4px;
}

.field {
  margin-bottom: 14px;
}
.field .lab {
  font-size: 11px;
  color: var(--v3-text-light);
  margin-bottom: 6px;
  display: block;
}
.input {
  width: 100%;
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 12px;
  padding: 10px 13px;
  font-size: 13px;
  color: var(--v3-text);
  font-family: inherit;
  outline: none;
}
.input:focus {
  border-color: var(--v3-primary);
}
.row2 {
  display: flex;
  gap: 8px;
}
.seg {
  display: flex;
  gap: 8px;
}
.seg span {
  flex: 1;
  text-align: center;
  font-size: 13px;
  padding: 9px;
  border: 1px solid var(--v3-border);
  border-radius: 12px;
  color: var(--v3-text-sub);
  background: var(--v3-surface);
  cursor: pointer;
}
.seg span.on {
  border-color: var(--v3-primary);
  color: var(--v3-primary);
  background: var(--v3-primary-soft);
  font-weight: 600;
}
.daypick {
  display: flex;
  gap: 6px;
}
.daypick span {
  width: 34px;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  border: 1px solid var(--v3-border);
  border-radius: 9px;
  background: var(--v3-surface);
  color: var(--v3-text-sub);
  cursor: pointer;
}
.daypick span.on {
  border-color: var(--v3-primary);
  color: var(--v3-primary);
  background: var(--v3-primary-soft);
  font-weight: 600;
}
.btn-primary {
  width: 100%;
  margin-top: 6px;
  background: var(--v3-primary);
  color: #fff;
  text-align: center;
  font-size: 14px;
  font-weight: 600;
  padding: 13px;
  border-radius: 14px;
  border: none;
  cursor: pointer;
}
.btn-primary:disabled {
  opacity: 0.6;
}

.hint {
  text-align: center;
  padding: 20px;
  color: var(--v3-text-light);
  font-size: 14px;
  cursor: pointer;
}
.hint.error {
  color: var(--danger);
}
</style>
