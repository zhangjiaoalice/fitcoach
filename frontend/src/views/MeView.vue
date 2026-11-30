<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import { clearToken } from "../api/client";
import { resetProfileCache } from "../router";
import Mascot from "../components/Mascot.vue";
import { getProfile } from "../api/profile";
import type { ProfileOut } from "../api/types";

interface MenuItem {
  icon: string;
  label: string;
  desc: string;
  route?: string; // 有 route 就跳转，无则暂时占位
}

const items: MenuItem[] = [
  { icon: "chat", label: "AI 教练", desc: "对话式健身减脂咨询", route: "chat" },
  { icon: "user", label: "个人画像", desc: "身高体重、目标、饮食偏好", route: "profile" },
  { icon: "record", label: "计划中心", desc: "查看与调整每周计划", route: "plan" },
  { icon: "doc", label: "健身知识库", desc: "RAG 知识问答来源", route: "knowledge" },
  // { icon: "spinner", label: "Agent Trace", desc: "工具调用与执行链路" },
];

const router = useRouter();
const profile = ref<ProfileOut | null>(null);

// 减脂天数：从画像创建时间算，纯展示；加载失败时降级为“—”
const dayCount = computed(() => {
  if (!profile.value) return null;
  const days =
    Math.floor((Date.now() - new Date(profile.value.created_at).getTime()) / 86400000) + 1;
  return Math.max(1, days);
});

onMounted(async () => {
  try {
    profile.value = await getProfile();
  } catch {
    // 顶部信息是非关键的，加载失败就显示占位，不阻断菜单
  }
});

function goItem(item: MenuItem): void {
  if (item.route) router.push({ name: item.route });
}

function logout(): void {
  clearToken();
  resetProfileCache();
  router.push({ name: "login" });
}
</script>

<template>
  <header class="hd">
    <div>
      <h1>我的</h1>
      <p>{{ dayCount ? `减脂第 ${dayCount} 天 · ⭐ Lv.5` : "开启你的减脂之旅" }}</p>
    </div>
    <Mascot type="momo" variant="avatar" :size="48" />
  </header>

  <button
    class="card glass"
    v-for="it in items"
    :key="it.label"
    @click="goItem(it)"
  >
    <span class="mi"
      ><Icon :name="it.icon" :size="18" color="var(--brand)" :width="1.8"
    /></span>
    <div class="tx">
      {{ it.label }}<small>{{ it.desc }}</small>
    </div>
    <span class="arrow">›</span>
  </button>

  <button class="logout" @click="logout">退出登录</button>
</template>

<style scoped>
.hd {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 0 18px;
}
.hd h1 {
  font-size: 21px;
  font-weight: 500;
  letter-spacing: -0.02em;
}
.hd p {
  font-size: 12px;
  color: var(--text-3);
  margin-top: 3px;
}
.av {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: var(--brand-grad);
  color: var(--on-brand);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 500;
}
.card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 15px;
  margin-bottom: 10px;
  width: 100%;
  text-align: left;
  color: inherit;
  cursor: pointer;
  border-radius: 12px;
}
.card:hover {
  background: rgba(255, 255, 255, 0.06);
}
.mi {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--brand-light);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.tx {
  flex: 1;
  font-size: 13px;
  color: var(--text-1);
}
.tx small {
  display: block;
  color: var(--text-4);
  font-size: 11px;
  margin-top: 2px;
}
.arrow {
  color: var(--text-4);
  font-size: 18px;
}
.logout {
  margin-top: 20px;
  width: 100%;
  padding: 12px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-3);
  border: 1px solid var(--hairline);
  font-size: 13px;
  cursor: pointer;
}
.logout:hover {
  color: var(--text-1);
  background: rgba(255, 255, 255, 0.08);
}
</style>
