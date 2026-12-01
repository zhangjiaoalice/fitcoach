<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import Mascot from "../components/Mascot.vue";
import { getKnowledgeById } from "../api/knowledge";
import { ApiError } from "../api/client";
import type { KnowledgeItem } from "../api/types";

const route = useRoute();
const router = useRouter();

const item = ref<KnowledgeItem | null>(null);
const loading = ref(true);
const errorMsg = ref<string | null>(null);

// 分类逻辑与列表页保持一致（只用 title 判断，不掺 content）
function categoryOf(title: string): string {
  if (/蛋白|碳水|脂肪|营养|膳食|饮食|热量|卡路里|断食/.test(title))
    return "营养";
  if (/训练|卧推|深蹲|硬拉|力量|有氧|拉伸|肌肉|运动|组数/.test(title))
    return "训练";
  if (/健康|疾病|损伤|安全|禁忌|不适/.test(title)) return "健康";
  return "营养";
}

// 分类 → 糖果色（卡通风格用硬色块 + 粗边框）
const categoryColor: Record<string, string> = {
  营养: "#FF9ED2",
  训练: "#3B82F6",
  健康: "#CE82FF",
};

const cat = computed(() => (item.value ? categoryOf(item.value.title) : ""));

// 正文按空行分段渲染；只做换行分段，不引 markdown 库，避免 XSS 和体积
const paragraphs = computed(() => {
  if (!item.value) return [];
  return item.value.content
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
});

async function load(): Promise<void> {
  loading.value = true;
  errorMsg.value = null;
  item.value = null;
  try {
    // route.params.id 是 string，后端参数是 int，必须 Number() 转换，否则 422
    const id = Number(route.params.id);
    if (!Number.isInteger(id)) {
      errorMsg.value = "无效的知识编号";
      return;
    }
    item.value = await getKnowledgeById(id);
  } catch (e: unknown) {
    // 404 来自单条接口；ApiError 由 apiFetch 对非 2xx 抛出
    if (e instanceof ApiError && e.status === 404) {
      errorMsg.value = "没找到这条知识，可能已被更新";
    } else {
      errorMsg.value = e instanceof Error ? e.message : "加载失败";
    }
  } finally {
    loading.value = false;
  }
}

function goBack(): void {
  if (window.history.length > 1) router.back();
  else router.push({ name: "knowledge" });
}

// 带着这条知识标题去问 AI 教练，复用 toolKey 链路（预填到输入框）
function askCoach(): void {
  const q = item.value ? `关于「${item.value.title}」，能给我讲讲吗？` : "";
  router.push({ name: "chat", query: { prefill: q } });
}

onMounted(load);
</script>

<template>
  <div class="detail-page">
    <header class="hd">
      <button class="back" @click="goBack" aria-label="返回">‹</button>
      <h2>知识详情</h2>
      <span class="dot-deco"></span>
    </header>

    <div v-if="loading" class="state">
      <Mascot type="momo" variant="avatar" :size="64" />
      <p>小满正在翻书…</p>
    </div>

    <div v-else-if="errorMsg" class="state err">
      <Mascot type="momo" variant="avatar" :size="64" />
      <p>{{ errorMsg }}</p>
      <button class="candy-btn" @click="load">再找一次</button>
    </div>

    <template v-else-if="item">
      <div class="hero-card">
        <span
          class="cat-tag"
          :style="{
            background: categoryColor[cat],
            borderColor: categoryColor[cat],
          }"
          >{{ cat }}</span
        >
        <h1>{{ item.title }}</h1>
        <div class="meta">
          <span class="meta-pill">{{ item.source }}</span>
          <span class="meta-pill">{{ item.token_count ?? 0 }} 字</span>
          <span class="meta-pill">{{ item.created_time.slice(0, 10) }}</span>
        </div>
      </div>

      <div class="content-card">
        <div class="content-head">
          <span class="book-ic">📖</span>
          <b>知识正文</b>
          <span class="rag-badge">RAG 命中来源</span>
        </div>
        <p v-for="(para, i) in paragraphs" :key="i" class="para">{{ para }}</p>
      </div>

      <div class="ask-card">
        <Mascot type="momo" variant="avatar" :size="52" />
        <div class="ask-text">
          <b>还没看懂？</b>
          <span>让 AI 教练用大白话给你讲讲</span>
        </div>
        <button class="candy-btn" @click="askCoach">问教练</button>
      </div>

      <p class="foot-note">这条内容来自本地知识库，AI 教练回答时会引用它 🌾</p>
    </template>
  </div>
</template>

<style scoped>
.detail-page {
  min-height: calc(100vh - 30px);
  margin: 0 -18px;
  padding: 16px 18px 28px;
  background: var(--bg-app);
}

.hd {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0 14px;
  border-bottom: 2px solid var(--glass-border);
  margin-bottom: 18px;
}
.hd h2 {
  flex: 1;
  font-size: 19px;
  font-weight: 700;
  color: var(--text-1);
}
.back {
  width: 34px;
  height: 34px;
  border: 2px solid var(--glass-border);
  background: var(--bg-elevated);
  border-radius: 50%;
  font-size: 24px;
  color: var(--text-1);
  cursor: pointer;
  line-height: 1;
  font-weight: 700;
}
.dot-deco {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--coral);
  border: 2px solid var(--text-1);
}

/* 加载 / 错误态 */
.state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 60px 20px;
  color: var(--text-2);
  font-size: 14px;
  text-align: center;
}
.state.err p {
  color: var(--danger);
}

/* 顶部标题卡 */
.hero-card {
  background: var(--bg-elevated);
  border: 2px solid var(--glass-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  padding: 18px 16px;
  margin-bottom: 16px;
  position: relative;
}
.cat-tag {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  color: #fff;
  padding: 4px 12px;
  border-radius: 999px;
  border: 2px solid;
  margin-bottom: 12px;
}
.hero-card h1 {
  font-size: 20px;
  font-weight: 800;
  line-height: 1.4;
  color: var(--text-1);
  margin-bottom: 12px;
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.meta-pill {
  font-size: 11px;
  color: var(--text-2);
  background: var(--brand-light);
  padding: 4px 10px;
  border-radius: 999px;
}

/* 正文卡 */
.content-card {
  background: var(--bg-elevated);
  border: 2px solid var(--glass-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  padding: 16px;
  margin-bottom: 16px;
}
.content-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
.content-head b {
  font-size: 15px;
  color: var(--text-1);
}
.book-ic {
  font-size: 18px;
}
.rag-badge {
  margin-left: auto;
  font-size: 10px;
  color: var(--brand-dark);
  background: var(--brand-light);
  padding: 3px 8px;
  border-radius: 6px;
  font-weight: 600;
}
.para {
  font-size: 14px;
  line-height: 1.85;
  color: var(--text-2);
  margin-bottom: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}
.para:last-child {
  margin-bottom: 0;
}

/* 问教练卡 */
.ask-card {
  display: flex;
  align-items: center;
  gap: 12px;
  background: var(--warning-light);
  border: 2px solid var(--warning);
  border-radius: var(--radius-lg);
  padding: 14px;
  margin-bottom: 14px;
}
.ask-text {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.ask-text b {
  font-size: 14px;
  color: var(--text-1);
}
.ask-text span {
  font-size: 11px;
  color: var(--text-2);
}

/* 糖果按钮：粗边框 + 硬阴影 */
.candy-btn {
  border: 2px solid var(--text-1);
  background: var(--brand);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  font-family: inherit;
  padding: 9px 16px;
  border-radius: 12px;
  cursor: pointer;
  box-shadow: var(--shadow-primary);
  white-space: nowrap;
}
.candy-btn:active {
  transform: translateY(3px);
  box-shadow: none;
}

.foot-note {
  text-align: center;
  font-size: 11px;
  color: var(--text-3);
  line-height: 1.6;
}
</style>
