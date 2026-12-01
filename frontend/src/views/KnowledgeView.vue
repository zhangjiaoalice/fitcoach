<script setup lang="ts">
/**
 * 健身知识库页（v3 精致质感）
 *   - 搜索 + 分类 chips + 条目列表
 *   - 数据来自 GET /knowledge（knowledge 表只读）
 *   - 这些条目正是 search_knowledge 工具检索命中的来源
 */
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { listKnowledge } from "../api/knowledge";
import type { KnowledgeItem } from "../api/types";

const router = useRouter();

const loading = ref(true);
const errorMsg = ref<string | null>(null);
const items = ref<KnowledgeItem[]>([]);
const keyword = ref("");
const activeCategory = ref("全部");

const CATEGORIES = ["全部", "营养", "训练", "健康"] as const;

// 后端 knowledge 表没有 category 字段，这里做前端粗分类。
// 关键：只用 title 判断（title 是分片的核心主题），不掺 content——
//   正文里一句"蛋白补充/热量缺口"就把训练段带偏成营养（踩过坑）。
// 若后续后端补了 category 列，改为用真实字段过滤即可。
function categoryOf(item: KnowledgeItem): string {
  const title = item.title;
  if (/蛋白|碳水|脂肪|营养|膳食|饮食|热量|卡路里|断食/.test(title)) return "营养";
  if (/训练|卧推|深蹲|硬拉|力量|有氧|拉伸|肌肉|运动|组数/.test(title)) return "训练";
  if (/健康|疾病|损伤|安全|禁忌|不适/.test(title)) return "健康";
  return "营养"; // 兜底
}

const categories = computed(() => {
  const result = [{ label: "全部", count: items.value.length }];
  for (const c of CATEGORIES.slice(1)) {
    result.push({
      label: c,
      count: items.value.filter((it) => categoryOf(it) === c).length,
    });
  }
  return result;
});

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return items.value.filter((it) => {
    const catOk =
      activeCategory.value === "全部" ||
      categoryOf(it) === activeCategory.value;
    const kwOk =
      !kw ||
      it.title.toLowerCase().includes(kw) ||
      it.source.toLowerCase().includes(kw) ||
      it.content.toLowerCase().includes(kw);
    return catOk && kwOk;
  });
});

// 按来源分组展示
const grouped = computed(() => {
  const map = new Map<string, KnowledgeItem[]>();
  for (const it of filtered.value) {
    const list = map.get(it.source) ?? [];
    list.push(it);
    map.set(it.source, list);
  }
  return Array.from(map.entries()).map(([source, list]) => ({ source, list }));
});

const sourceCount = computed(
  () => new Set(items.value.map((i) => i.source)).size
);

async function load(): Promise<void> {
  loading.value = true;
  errorMsg.value = null;
  try {
    items.value = await listKnowledge();
  } catch (e: unknown) {
    errorMsg.value = e instanceof Error ? e.message : "加载失败";
    items.value = [];
  } finally {
    loading.value = false;
  }
}

// 点卡片跳详情页（带 id，详情页会自己拉列表按 id 找，支持直接刷新）
function openDetail(it: KnowledgeItem): void {
  router.push({ name: "knowledge-detail", params: { id: String(it.id) } });
}

onMounted(load);
</script>

<template>
  <div class="v3-page">
    <header class="hd">
      <button class="back" @click="router.push({ name: 'me' })">‹</button>
      <h2>健身知识库</h2>
      <span class="action muted">RAG 来源</span>
    </header>

    <div v-if="loading" class="hint">加载中…</div>
    <div v-else-if="errorMsg" class="hint error" @click="load">
      {{ errorMsg }}，点击重试
    </div>
    <template v-else>
      <div class="searchbar">
        <span class="ic"></span>
        <input v-model="keyword" placeholder="搜索标题或来源…" />
      </div>

      <div class="chips">
        <span
          v-for="c in categories"
          :key="c.label"
          :class="{ on: activeCategory === c.label }"
          @click="activeCategory = c.label"
          >{{ c.label }} {{ c.count }}</span
        >
      </div>

      <div class="metrics">
        <div class="metric">
          <div class="label">知识条目</div>
          <div class="num">{{ items.length }}</div>
        </div>
        <div class="metric">
          <div class="label">来源数</div>
          <div class="num">{{ sourceCount }}</div>
        </div>
        <div class="metric">
          <div class="label">结果</div>
          <div class="num hl">{{ filtered.length }}</div>
        </div>
      </div>

      <div v-if="filtered.length === 0" class="empty">
        <p class="empty-title">没有匹配的条目</p>
        <p class="empty-sub">换个关键词或分类试试</p>
      </div>

      <div v-for="group in grouped" :key="group.source">
        <p class="src-group">{{ group.source }}</p>
        <div
          v-for="it in group.list"
          :key="it.id"
          class="doc-item"
          role="button"
          tabindex="0"
          :aria-label="`查看知识详情：${it.title}`"
          @click="openDetail(it)"
          @keydown.enter="openDetail(it)"
          @keydown.space.prevent="openDetail(it)"
        >
          <div class="item-head">
            <span class="src">{{ it.source }}</span>
            <span class="more" aria-hidden="true">›</span>
          </div>
          <h3>{{ it.title }}</h3>
          <p class="snippet">{{ it.content }}</p>
          <div class="foot">
            <span>{{ categoryOf(it) }} · {{ it.token_count ?? 0 }} 字</span>
            <span>{{ it.created_time.slice(0, 10) }}</span>
          </div>
        </div>
      </div>

      <p class="note">
        这些条目正是 AI 教练 search_knowledge
        工具检索命中的来源，回答会引用它们。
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
  font-size: 12px;
}
.action.muted {
  color: var(--v3-text-light);
}

.searchbar {
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 12px;
  padding: 10px 13px;
  margin-bottom: 14px;
}
.searchbar .ic {
  width: 14px;
  height: 14px;
  border: 1.6px solid var(--v3-text-light);
  border-radius: 50%;
  position: relative;
  flex-shrink: 0;
}
.searchbar .ic::after {
  content: "";
  position: absolute;
  width: 6px;
  height: 1.6px;
  background: var(--v3-text-light);
  right: -4px;
  bottom: -2px;
  transform: rotate(45deg);
}
.searchbar input {
  flex: 1;
  border: none;
  outline: none;
  font-size: 13px;
  color: var(--v3-text);
  background: transparent;
  font-family: inherit;
}
.searchbar input::placeholder {
  color: var(--v3-text-light);
}

.chips {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.chips span {
  font-size: 12px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--v3-border);
  color: var(--v3-text-sub);
  background: var(--v3-surface);
  cursor: pointer;
}
.chips span.on {
  background: var(--v3-text);
  color: #fff;
  border-color: var(--v3-text);
}

.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 18px;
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
  color: var(--v3-text);
}
.metric .num.hl {
  color: var(--v3-primary);
}

.src-group {
  font-size: 12px;
  font-weight: 600;
  color: var(--v3-text-sub);
  margin: 4px 0 10px 2px;
}
.doc-item {
  background: var(--v3-surface);
  border: 1px solid var(--v3-border);
  border-radius: 14px;
  padding: 13px 14px;
  margin-bottom: 10px;
  cursor: pointer;
  transition: border-color .15s, transform .15s, box-shadow .15s;
}
.doc-item:hover {
  border-color: var(--v3-primary);
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(59,130,246,.12);
}
.doc-item:focus-visible {
  outline: 2px solid var(--v3-primary);
  outline-offset: 2px;
}
.item-head { display: flex; align-items: center; justify-content: space-between; }
.doc-item .src {
  display: inline-block;
  font-size: 10px;
  font-weight: 600;
  color: var(--v3-primary);
  background: var(--v3-primary-soft);
  padding: 3px 8px;
  border-radius: 6px;
  margin-bottom: 8px;
}
.doc-item .more { font-size: 20px; color: var(--v3-text-light); line-height: 1; }
.doc-item:hover .more { color: var(--v3-primary); }
.doc-item h3 {
  font-size: 14px;
  font-weight: 700;
  line-height: 1.45;
  margin-bottom: 7px;
  color: var(--v3-text);
}
.doc-item .snippet {
  font-size: 12px;
  color: var(--v3-text-sub);
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.doc-item .foot {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--v3-text-light);
  margin-top: 10px;
}

.empty {
  text-align: center;
  padding: 32px 0;
}
.empty-title {
  font-size: 14px;
  color: var(--v3-text-sub);
  margin-bottom: 4px;
}
.empty-sub {
  font-size: 12px;
  color: var(--v3-text-light);
}
.note {
  font-size: 11px;
  color: var(--v3-text-light);
  line-height: 1.6;
  margin-top: 12px;
  text-align: center;
  padding-bottom: 60px;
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
