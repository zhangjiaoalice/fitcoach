<script setup lang="ts">
/**
 * 健身知识库页（v3 精致质感）
 *   - 搜索 + 分类 chips + 条目列表
 *   - 数据来自 GET /knowledge/page（游标分页 + 触底加载）
 *   - 搜索/分类都下推到后端，前端不再本地过滤——分页后本地过滤会漏结果
 *   - 分类计数来自 GET /knowledge/stats
 *   - 这些条目正是 search_knowledge 工具检索命中的来源
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { getKnowledgeStats, listKnowledgePage } from "../api/knowledge";
import type { KnowledgeItem, KnowledgeStatsOut } from "../api/types";

const router = useRouter();

const PAGE_SIZE = 20;

const loading = ref(true); // 首屏加载
const errorMsg = ref<string | null>(null);
const items = ref<KnowledgeItem[]>([]); // 累积条目
const keyword = ref("");
const activeCategory = ref("全部");
const CATEGORIES = ["全部", "营养", "训练", "健康"] as const;

// 游标分页状态
const cursor = ref<number | null>(null);
const hasMore = ref(true);
const loadingMore = ref(false); // 触底加载锁，防重复触发
const loadMoreError = ref(false); // 触底失败标记：不覆盖整页，只在底部提示重试
const sentinel = ref<HTMLElement | null>(null);

// 后端给的计数
const stats = ref<KnowledgeStatsOut | null>(null);
const total = ref(0); // 当前过滤条件下的总数（分页接口给）

// 分类计数读后端 stats；未到时用 0 兜底，避免前端一套分类口径、后端一套
const categories = computed(() => {
  const result = [{ label: "全部", count: stats.value?.total ?? 0 }];
  for (const c of CATEGORIES.slice(1)) {
    result.push({ label: c, count: stats.value?.categories[c] ?? 0 });
  }
  return result;
});

// 按来源分组展示（基于已加载 items，跨页用 Map 合并，顺序稳定）
const grouped = computed(() => {
  const map = new Map<string, KnowledgeItem[]>();
  for (const it of items.value) {
    const list = map.get(it.source) ?? [];
    list.push(it);
    map.set(it.source, list);
  }
  return Array.from(map.entries()).map(([source, list]) => ({ source, list }));
});

const sourceCount = computed(
  () => new Set(items.value.map((i) => i.source)).size
);

// reqSeq 自增，只接受最后一次请求的结果，防搜索防抖/切分类时的竞态覆盖
let reqSeq = 0;

async function loadPage(reset = false): Promise<void> {
  const seq = ++reqSeq;
  if (reset) {
    items.value = [];
    cursor.value = null;
    hasMore.value = true;
    errorMsg.value = null;
    loadMoreError.value = false;
    loading.value = true;
  } else {
    // 触底：上锁 + 边界判断，防止同一页被拉两次
    if (loading.value || loadingMore.value || !hasMore.value) return;
    loadingMore.value = true;
  }

  try {
    const res = await listKnowledgePage({
      keyword: keyword.value.trim() || undefined,
      category:
        activeCategory.value === "全部" ? undefined : activeCategory.value,
      cursor: cursor.value,
      size: PAGE_SIZE,
    });
    if (seq !== reqSeq) return; // 已被更新的请求取代，丢弃本次结果
    if (reset) items.value = res.items;
    else items.value.push(...res.items);
    cursor.value = res.next_cursor;
    hasMore.value = res.has_more;
    total.value = res.total;
  } catch (e: unknown) {
    if (seq !== reqSeq) return;
    // 首屏失败才进 errorMsg（整页错误态）；触底失败只标记，保留已加载列表
    const msg = e instanceof Error ? e.message : "加载失败";
    if (reset) errorMsg.value = msg;
    else loadMoreError.value = true;
  } finally {
    if (seq !== reqSeq) return;
    loading.value = false;
    loadingMore.value = false;
  }

  // 数据不足一屏时 sentinel 仍在视口内，observer 不会再触发，主动补页
  if (seq === reqSeq && hasMore.value) {
    await nextTick();
    const el = sentinel.value;
    if (el && el.getBoundingClientRect().top < window.innerHeight + 80) {
      void loadPage(false);
    }
  }
}

async function loadStats(): Promise<void> {
  // 计数失败不挡主流程，chips 显示 0 即可
  try {
    stats.value = await getKnowledgeStats();
  } catch {
    /* 静默 */
  }
}

function selectCategory(c: string): void {
  if (activeCategory.value === c) return;
  activeCategory.value = c;
  void loadPage(true); // 换分类必须从头分页
}

let searchTimer: ReturnType<typeof setTimeout> | undefined;
watch(keyword, () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => void loadPage(true), 350);
});

let observer: IntersectionObserver | undefined;
watch(sentinel, (el) => {
  if (!observer) return;
  observer.disconnect();
  if (el) observer.observe(el);
});

onMounted(() => {
  void loadStats();
  void loadPage(true);
  observer = new IntersectionObserver(
    (entries) => {
      const entry = entries[0];
      if (
        entry?.isIntersecting &&
        !loading.value &&
        !loadingMore.value &&
        hasMore.value
      ) {
        void loadPage(false);
      }
    },
    { rootMargin: "80px" } // 提前 80px 触发，滚动更顺
  );
  if (sentinel.value) observer.observe(sentinel.value);
});

onUnmounted(() => {
  observer?.disconnect();
  if (searchTimer) clearTimeout(searchTimer);
});

// 点卡片跳详情页（详情页改调单条接口，支持直接刷新）
function openDetail(it: KnowledgeItem): void {
  router.push({ name: "knowledge-detail", params: { id: String(it.id) } });
}
</script>

<template>
  <div class="v3-page">
    <header class="hd">
      <button class="back" @click="router.push({ name: 'me' })">‹</button>
      <h2>健身知识库</h2>
      <span class="action muted">RAG 来源</span>
    </header>

    <div v-if="loading" class="hint">加载中…</div>
    <div v-else-if="errorMsg" class="hint error" @click="loadPage(true)">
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
          @click="selectCategory(c.label)"
          >{{ c.label }} {{ c.count }}</span
        >
      </div>

      <div class="metrics">
        <div class="metric">
          <div class="label">知识条目</div>
          <div class="num">{{ stats?.total ?? 0 }}</div>
        </div>
        <div class="metric">
          <div class="label">来源数</div>
          <div class="num">{{ sourceCount }}</div>
        </div>
        <div class="metric">
          <div class="label">结果</div>
          <div class="num hl">{{ total }}</div>
        </div>
      </div>

      <div v-if="items.length === 0 && !loading" class="empty">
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
            <span>{{ it.token_count ?? 0 }} 字</span>
            <span>{{ it.created_time.slice(0, 10) }}</span>
          </div>
        </div>
      </div>

      <div
        ref="sentinel"
        class="sentinel"
        :class="{ retry: loadMoreError }"
        @click="loadMoreError && loadPage(false)"
      >
        {{
          loadingMore
            ? "加载中…"
            : loadMoreError
            ? "加载失败，点击重试"
            : hasMore
            ? "上滑加载更多"
            : "没有更多了"
        }}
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
  transition: border-color 0.15s, transform 0.15s, box-shadow 0.15s;
}
.doc-item:hover {
  border-color: var(--v3-primary);
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.12);
}
.doc-item:focus-visible {
  outline: 2px solid var(--v3-primary);
  outline-offset: 2px;
}
.item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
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
.doc-item .more {
  font-size: 20px;
  color: var(--v3-text-light);
  line-height: 1;
}
.doc-item:hover .more {
  color: var(--v3-primary);
}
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
.sentinel {
  text-align: center;
  font-size: 12px;
  color: var(--v3-text-light);
  padding: 14px 0;
}
.sentinel.retry {
  color: var(--danger);
  cursor: pointer;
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
