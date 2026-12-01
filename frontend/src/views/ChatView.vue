<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from "vue";
import { useRouter, useRoute } from "vue-router";

import Icon from "../components/Icon.vue";
import { chatStream, getHistory } from "../api/agent";
import { ApiError } from "../api/client";
import Mascot from "../components/Mascot.vue";
import { emit as emitBus, type DataScope } from "../lib/eventBus";
import { getOrCreateSessionId } from '../api/client'

const sessionId = getOrCreateSessionId()

/**
 * 工具名 → 影响的数据域映射。
 * Agent 调用写入类工具落库后，前端据此 emit "data-changed"，
 * 让 Dashboard / 记录页等订阅方按需刷新。
 *
 * 只枚举「写入类」工具；query_* 读接口不改状态，不需要上报。
 */
const TOOL_SCOPE_MAP: Record<string, DataScope[]> = {
  log_diet: ["diet"],
  log_water: ["water"],
  log_workout: ["workout"],
  log_weight: ["weight"],
};

/**
 * 判断工具执行是否成功：没有 error 字段即视为成功。
 * 失败场景数据库没变化，emit 出去只会让订阅方做无效刷新。
 */
function isToolResultOk(result: Record<string, unknown> | undefined): boolean {
  if (!result) return false;
  return !("error" in result);
}

const router = useRouter();
// 获取路由参数
const route = useRoute();

const { toolKey, prefill } = route.query;
// plan 弹层的默认预填词：从计划中心跳过来时用，贴合画像生成减脂计划
const PLAN_PREFILL = "根据我的画像帮我生成一份减脂计划";

function goBack(): void {
  if (window.history.length > 1) router.back();
  else router.push({ name: "dashboard" });
}

/**
 * 对话消息 —— 三种类型：
 *   - user      用户气泡
 *   - assistant AI 气泡（可能带工具调用记录），文本会随 SSE delta 逐步增长
 *   - error     错误提示
 */
interface UserMessage {
  id: number;
  type: "user";
  text: string;
}

interface ToolCallTrace {
  name: string;
  arguments: Record<string, unknown>;
  status: "running" | "done" | "error";
  result?: Record<string, unknown>;
}

interface AssistantMessage {
  id: number;
  type: "assistant";
  text: string;
  toolCalls: ToolCallTrace[];
  iterations: number;
  streaming: boolean; // true 时显示光标 / 打字中
}

interface ErrorMessage {
  id: number;
  type: "error";
  text: string;
}

type ChatMessage = UserMessage | AssistantMessage | ErrorMessage;

const messages = ref<ChatMessage[]>([
  {
    id: 0,
    type: "assistant",
    text: "你好，我是你的 FitCoach AI 教练。可以问我：\n\n· 我的画像是什么？\n· 帮我推荐一份适合减脂的午餐\n· 我最近一周体重变化怎样？",
    toolCalls: [],
    iterations: 0,
    streaming: false,
  },
]);

const inputText = ref("");
const sending = ref(false);
const scrollRef = ref<HTMLElement | null>(null);

// ─────────────────────────────────────────────
// 快捷工具栏：点击弹层快速记录饮食/体重/饮水/训练
// ─────────────────────────────────────────────
interface QuickTool {
  key: "diet" | "weight" | "water" | "workout" | "plan";
  emoji: string;
  label: string;
  placeholder: string;
  color: string;
  prefix: string; // 发消息时自动拼在前面，方便 Momo 识别意图
}

const quickTools: QuickTool[] = [
  {
    key: "diet",
    emoji: "🍱",
    label: "记饮食",
    placeholder: "例：我今天中午吃了 1 个汉堡",
    color: "#FF9F6B",
    prefix: "帮我记录饮食：",
  },
  {
    key: "weight",
    emoji: "⚖️",
    label: "记体重",
    placeholder: "例：今早体重 67.5 公斤",
    color: "#EF4444",
    prefix: "帮我记录体重：",
  },
  {
    key: "water",
    emoji: "💧",
    label: "记饮水",
    placeholder: "例：刚喝了 500 毫升白开水",
    color: "#14B8A6",
    prefix: "帮我记录饮水：",
  },
  {
    key: "workout",
    emoji: "🏋️",
    label: "记训练",
    placeholder: "例：今天跑步 30 分钟，中强度",
    color: "#3B82F6",
    prefix: "帮我记录训练：",
  },
  {
    key: "plan",
    emoji: "📋",
    label: "生成计划",
    placeholder: "例：帮我做一份一周减脂训练计划",
    color: "#8B5CF6",
    prefix: "",
  },
];

const activeTool = ref<QuickTool | null>(null);
const toolInput = ref("");

function openTool(t: QuickTool, preset = ""): void {
  activeTool.value = t;
  // 有预填词就用它，否则清空（手动点工具栏时保持空输入框）
  toolInput.value = preset;
  // 聚焦到弹层 input（nextTick 等 DOM 挂上）
  void nextTick(() => {
    const el = document.getElementById(
      "tool-sheet-input"
    ) as HTMLInputElement | null;
    el?.focus();
  });
}

function closeTool(): void {
  activeTool.value = null;
  toolInput.value = "";
}

async function submitTool(): Promise<void> {
  const t = activeTool.value;
  if (!t) return;
  const raw = toolInput.value.trim();
  if (!raw) return;
  // 拼上前缀送到 chat
  inputText.value = t.prefix + raw;
  closeTool();
  await handleSend();
}

let nextId = 1;

// ─────────────────────────────────────────────
// 打字机平滑层
//   Kimi 每帧 delta 是 5-20 字/帧,直接 append 会看到"顿一下、蹦几个字"
//   平滑做法:把 delta 拆成单字塞进队列,定时器每 TICK_MS 抽 1 字追加到气泡
// ─────────────────────────────────────────────
const TYPING_TICK_MS = 25; // 每 25ms 打 1 字 ≈ 40 字/秒,接近人类阅读速度
let pendingChars: string[] = [];
let typingTimer: number | null = null;
let streamEnded = false; // 后端 SSE 是否已推完(done/error 到达)
let currentAiMsg: AssistantMessage | null = null;

function enqueueChars(chunk: string): void {
  // Array.from 正确切割 emoji / 中文(不像 split('') 会拆坏代理对)
  pendingChars.push(...Array.from(chunk));
  startTyping();
}

function startTyping(): void {
  if (typingTimer !== null) return;
  typingTimer = window.setInterval(tickTyping, TYPING_TICK_MS);
}

function tickTyping(): void {
  const msg = currentAiMsg;
  if (!msg) {
    stopTyping();
    return;
  }
  // 一次抽一个字追加
  const ch = pendingChars.shift();
  if (ch !== undefined) {
    msg.text += ch;
    // 打字时用智能滚动:用户如果在往上翻,就不打扰
    void nextTick(autoScrollIfNearBottom);
    return;
  }
  // 队列空了 —— 如果 SSE 也结束了,才真正停打字
  if (streamEnded) {
    msg.streaming = false;
    stopTyping();
  }
  // 否则等下一个 delta 到来,继续 tick(定时器保持运行,空转即可)
}

function stopTyping(): void {
  if (typingTimer !== null) {
    window.clearInterval(typingTimer);
    typingTimer = null;
  }
}

function pushMessage(
  msg: ChatMessage
): AssistantMessage | UserMessage | ErrorMessage {
  messages.value.push(msg);
  void nextTick(scrollToBottom);
  return msg;
}

function scrollToBottom(): void {
  const el = scrollRef.value;
  if (!el) return;
  el.scrollTop = el.scrollHeight;
}

/**
 * 智能滚动: 用户如果没主动往上翻(距离底部 < 60px),自动跟着新内容滚到底
 * 用户主动往上翻回看历史,就别打扰他
 */
function autoScrollIfNearBottom(): void {
  const el = scrollRef.value;
  if (!el) return;
  const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
  if (distanceToBottom < 60) {
    el.scrollTop = el.scrollHeight;
  }
}

async function handleSend(): Promise<void> {
  const text = inputText.value.trim();
  if (!text || sending.value) return;

  // 1. 用户消息落到视图
  pushMessage({ id: nextId++, type: "user", text });
  inputText.value = "";
  sending.value = true;

  // 2. 预先 push 一条空 assistant 消息作为流式渲染的载体
  //    push 之后必须从 messages.value 里拿回 proxy 版本 —— 直接改原始对象
  //    不走 Vue reactive setter, 视图不会更新。
  const aiMsgRaw: AssistantMessage = {
    id: nextId++,
    type: "assistant",
    text: "",
    toolCalls: [],
    iterations: 0,
    streaming: true,
  };
  messages.value.push(aiMsgRaw);
  void nextTick(scrollToBottom);
  // 拿回 reactive proxy —— 后续所有 mutation 都走它,才会触发视图更新
  const aiMsg = messages.value[messages.value.length - 1] as AssistantMessage;

  // 重置打字机状态,绑定到当前这条 AI 消息
  pendingChars = [];
  streamEnded = false;
  currentAiMsg = aiMsg;

  try {
    await chatStream({
      message: text,
      session_id: sessionId, // 每次对话都用同一个 sessionId
      onEvent: (event) => {
        switch (event.type) {
          case "delta":
            // 不直接写 aiMsg.text,塞进打字机队列 → 定时器逐字追加
            enqueueChars(event.content);
            break;

          case "tool_start":
            aiMsg.toolCalls.push({
              name: event.name,
              arguments: event.arguments,
              status: "running",
            });
            void nextTick(autoScrollIfNearBottom);
            break;

          case "tool_result": {
            // 找最后一个同名 running 的卡片，改成 done
            for (let i = aiMsg.toolCalls.length - 1; i >= 0; i--) {
              const tc = aiMsg.toolCalls[i];
              if (tc.name === event.name && tc.status === "running") {
                tc.status = "done";
                tc.result = event.result;
                break;
              }
            }

            // 写入类工具且执行成功 → 通知看板刷新
            const scope = TOOL_SCOPE_MAP[event.name];
            if (scope && isToolResultOk(event.result)) {
              emitBus("data-changed", {
                scope,
                source: `agent:${event.name}`,
              });
            }
            break;
          }

          case "done":
            aiMsg.iterations = event.iterations;
            // 标记 SSE 已结束 —— 队列打完后 tickTyping 会自然停下并清光标
            streamEnded = true;
            // 如果队列已空,tick 会在下一次触发时收尾;若已停(队列曾空过),这里主动重启一下
            startTyping();
            break;

          case "error":
            streamEnded = true;
            startTyping();
            pushMessage({
              id: nextId++,
              type: "error",
              text: event.message,
            });
            break;
        }
      },
    });
  } catch (err) {
    streamEnded = true;
    startTyping();
    const detail =
      err instanceof ApiError ? err.message : "网络异常，请稍后再试";
    pushMessage({ id: nextId++, type: "error", text: detail });
  } finally {
    sending.value = false;
    // 注意:不在这里 stopTyping / streaming=false,让打字机自然消化队列
  }
}

function toolIcon(name: string): string {
  if (name.includes("profile")) return "user";
  if (name.includes("diet")) return "fork";
  if (name.includes("workout")) return "flame";
  if (name.includes("weight")) return "scale";
  return "spinner";
}

function toolLabel(name: string): string {
  const map: Record<string, string> = {
    query_user_profile: "查询用户画像",
    query_diet_by_date: "查询饮食记录",
    query_workout_by_date: "查询训练记录",
    query_weight_trend: "查询体重趋势",
  };
  return map[name] ?? name;
}

function toolStatusLabel(status: ToolCallTrace["status"]): string {
  return status === "running" ? "进行中" : status === "done" ? "完成" : "失败";
}

/**
 * 会话历史回放：进入聊天页时从后端拉取该 session 的历史气泡。
 * 情景记忆已落库，但前端之前只写不读——刷新页面气泡会丢失。
 * 这里补上"读"的环节，让刷新后历史对话还在。
 *
 * 注意：欢迎语(id=0)保留在最前，历史消息用 nextId++ 追加其后，
 *       保证 id 不与后续新消息冲突。回放失败不阻断聊天。
 */
async function replayHistory(): Promise<void> {
  try {
    const data = await getHistory(sessionId);
    if (!data.messages || data.messages.length === 0) return;
    const replayed: ChatMessage[] = data.messages.map((m) => {
      if (m.role === "user") {
        return { id: nextId++, type: "user", text: m.content };
      }
      return {
        id: nextId++,
        type: "assistant",
        text: m.content,
        toolCalls: [],        // 历史只存了文本，工具调用记录在 agent_traces 里
        iterations: 0,
        streaming: false,
      };
    });
    messages.value.push(...replayed);
    await nextTick();
    scrollToBottom();
  } catch (e) {
    // 回放是非关键路径，失败就静默（比如后端接口挂了）
    console.warn("[ChatView] 历史回放失败:", e);
  }
}

onMounted(() => {
  scrollToBottom();
  void replayHistory();
  const preset =
    typeof prefill === "string" && prefill.trim() ? prefill : "";

  // 从其他页面带 toolKey 跳来：自动弹起对应工具弹层（prefill 填进弹层）
  if (toolKey) {
    const t = quickTools.find((item) => item.key === toolKey);
    if (t) {
      // plan 工具没显式 prefill 时用默认提示词
      openTool(t, preset || (t.key === "plan" ? PLAN_PREFILL : ""));
    }
  } else if (preset) {
    // 没带 toolKey 但带了 prefill（如知识库详情页"问教练"）：填进主输入框
    inputText.value = preset;
  }
});
onUnmounted(stopTyping);
</script>

<template>
  <div class="chat-page">
    <header class="hd">
      <button class="back" @click="goBack" aria-label="返回">
        <svg
          viewBox="0 0 24 24"
          width="20"
          height="20"
          fill="none"
          stroke="currentColor"
          stroke-width="2.2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M15 18l-6-6 6-6" />
        </svg>
      </button>
      <div class="title">
        <h1>小黑米AI教练</h1>
        <p>Kimi 驱动 · 可查画像 / 饮食 / 训练 / 体重</p>
      </div>
      <Mascot type="hero" variant="avatar" :size="40" />
    </header>

    <div ref="scrollRef" class="msgs">
      <template v-for="m in messages" :key="m.id">
        <!-- 用户气泡（右侧挂 Momo 头像） -->
        <div v-if="m.type === 'user'" class="row row-user">
          <div class="bub bu">{{ m.text }}</div>
          <Mascot type="momo" variant="avatar" :size="34" class="row-avatar" />
        </div>

        <!-- AI 气泡（左侧挂 Hero 头像；工具调用卡片 + 回复文本 + typing 三点共用一个 avatar） -->
        <template v-else-if="m.type === 'assistant'">
          <div class="row row-ai">
            <Mascot
              type="hero"
              variant="avatar"
              :size="34"
              class="row-avatar"
            />
            <div class="row-main">
              <div
                v-for="(tc, ti) in m.toolCalls"
                :key="`${m.id}-tc-${ti}`"
                class="tool glass"
              >
                <span class="ic brand">
                  <Icon
                    :name="toolIcon(tc.name)"
                    :size="14"
                    color="var(--brand)"
                    :width="2.2"
                  />
                </span>
                <span>{{ toolLabel(tc.name) }}</span>
                <span class="st" :class="tc.status">{{
                  toolStatusLabel(tc.status)
                }}</span>
              </div>
              <!-- 空文本 + 未流式结束时不渲染气泡（避免闪一个空 bubble） -->
              <div v-if="m.text || !m.streaming" class="bub ba">
                <span>{{ m.text }}</span
                ><span v-if="m.streaming" class="cursor" />
              </div>
              <!-- 正在生成：无 text + 无工具时显示三点动画，嵌在同一个 row-main 里避免双头像 -->
              <div
                v-if="m.streaming && !m.text && m.toolCalls.length === 0"
                class="typing"
              >
                <span class="dot" />
                <span class="dot" />
                <span class="dot" />
              </div>
            </div>
          </div>
        </template>

        <!-- 错误提示 -->
        <div v-else class="tool risk">
          <span class="ic warn"
            ><Icon name="warn" :size="14" color="var(--warn)" :width="2.2"
          /></span>
          <span style="color: var(--warn)">{{ m.text }}</span>
        </div>
      </template>
    </div>

    <div class="footer-btn">
      <!-- 快捷工具栏 -->
      <div class="toolbar">
        <button
          v-for="t in quickTools"
          :key="t.key"
          class="tool-chip"
          :style="{ '--chip-color': t.color } as any"
          @click="openTool(t)"
        >
          <span class="chip-emoji">{{ t.emoji }}</span>
          <span class="chip-label">{{ t.label }}</span>
        </button>
      </div>

      <form class="composer" @submit.prevent="handleSend">
        <input
          v-model="inputText"
          type="text"
          placeholder="问点什么，比如'我今天该吃啥？'"
          :disabled="sending"
          autofocus
        />
        <button type="submit" :disabled="sending || !inputText.trim()">
          <Icon name="check" :size="18" color="var(--on-brand)" :width="2.4" />
        </button>
      </form>
    </div>

    <!-- 工具弹层（底部抽屉） -->
    <transition name="sheet">
      <div v-if="activeTool" class="tool-mask" @click.self="closeTool">
        <div class="tool-sheet">
          <div class="sheet-head">
            <span
              class="sheet-emoji"
              :style="{ background: activeTool.color + '22' }"
            >
              {{ activeTool.emoji }}
            </span>
            <span class="sheet-title">{{ activeTool.label }}</span>
            <button class="sheet-close" @click="closeTool">✕</button>
          </div>

          <!-- 可选图片占位，MVP 不实现，保持 UI 一致 -->
          <div v-if="activeTool.key === 'diet'" class="sheet-photo">
            <span class="photo-ic">📷</span>
            <span class="photo-tip">添加食物和饮食照片</span>
          </div>

          <form class="sheet-form" @submit.prevent="submitTool">
            <input
              id="tool-sheet-input"
              v-model="toolInput"
              type="text"
              :placeholder="activeTool.placeholder"
              :disabled="sending"
            />
            <button
              type="button"
              class="sheet-plus"
              @click="submitTool"
              :disabled="!toolInput.trim() || sending"
            >
              <span class="plus">+</span>
            </button>
            <button
              type="submit"
              class="sheet-send"
              :disabled="!toolInput.trim() || sending"
            >
              <Icon name="check" :size="18" color="#fff" :width="2.4" />
            </button>
          </form>
        </div>
      </div>
    </transition>
  </div>
</template>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  /* 关键: 用 height 而非 min-height,才能约束 flex 子项的滚动区域 */
  height: calc(100vh - 28px); /* 减去 PhoneShell 的 notch 28 */
  overflow: hidden; /* 页面本身不滚,内部 .msgs 滚 */
}

.hd {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 0 14px;
  flex-shrink: 0; /* header 不挤压 */
}
.back {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 0;
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-1);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}
.back:hover {
  background: rgba(255, 255, 255, 0.09);
}
.title {
  flex: 1;
}
.title h1 {
  font-size: 18px;
  font-weight: 500;
  letter-spacing: -0.02em;
}
.title p {
  font-size: 11px;
  color: var(--text-3);
  margin-top: 2px;
}
.av {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--brand-grad);
  color: var(--on-brand);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 500;
  flex-shrink: 0;
}

.msgs {
  flex: 1;
  min-height: 0; /* flex 子项拿到剩余高度 + auto 滚动的关键 */
  overflow-y: auto;
  padding: 4px 0 130px; /* 底部预留 toolbar + composer 高度,消息不被挡 */
  -webkit-overflow-scrolling: touch;
}

.bub {
  max-width: 82%;
  padding: 11px 14px;
  font-size: 13px;
  line-height: 1.55;
  margin-bottom: 10px;
  border-radius: 16px;
  white-space: pre-wrap;
  word-break: break-word;
}
.bu {
  background: var(--brand-grad);
  color: var(--on-brand);
  border-bottom-right-radius: 5px;
  margin-bottom: 0; /* row 已经控制了间距 */
}
.ba {
  color: var(--text-2);
  background: var(--brand-light);
  border: 1px solid var(--hairline);
  border-bottom-left-radius: 5px;
  margin-bottom: 0;
}

/* ========== 消息行（气泡 + 头像） ========== */
.row {
  display: flex;
  align-items: flex-start; /* 头像底对齐气泡顶 */
  gap: 8px;
  margin-bottom: 10px;
}
.row-user {
  justify-content: flex-end; /* 用户气泡靠右，头像在最右 */
}
.row-ai {
  justify-content: flex-start;
}
.row-main {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0; /* 让 flex 子项允许缩小，避免气泡溢出 */
  max-width: calc(100% - 44px); /* 头像 34 + gap 8 + 预留 2 */
}
.row-avatar {
  flex-shrink: 0;
  border: 2px solid var(--glass-border);
  background: var(--bg-elevated);
}

.tool {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--text-2);
  border-radius: 12px;
}
.tool .ic {
  width: 26px;
  height: 26px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.ic.brand {
  background: rgba(16, 185, 129, 0.14);
}
.ic.warn {
  background: rgba(234, 179, 8, 0.18);
}
.tool .st {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-3);
}
.tool .st.running {
  color: var(--brand-bright);
}
.tool .st.done {
  color: var(--brand-bright);
}
.tool .st.error {
  color: var(--warn);
}
.risk {
  background: rgba(234, 179, 8, 0.1);
  border: 1px solid rgba(234, 179, 8, 0.25);
}

/* 流式光标 —— 追在气泡最后一个字后面闪 */
.cursor {
  display: inline-block;
  width: 2px;
  height: 14px;
  vertical-align: -3px;
  margin-left: 2px;
  background: var(--brand-bright);
  animation: blink 1s steps(2) infinite;
}
@keyframes blink {
  50% {
    opacity: 0;
  }
}

/* 三点打字动画 */
.typing {
  display: inline-flex;
  gap: 4px;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--hairline);
  border-radius: 16px;
  border-bottom-left-radius: 5px;
  margin-bottom: 10px;
}
.typing .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-3);
  animation: bounce 1.2s infinite ease-in-out;
}
.typing .dot:nth-child(2) {
  animation-delay: 0.15s;
}
.typing .dot:nth-child(3) {
  animation-delay: 0.3s;
}
@keyframes bounce {
  0%,
  60%,
  100% {
    transform: translateY(0);
    opacity: 0.4;
  }
  30% {
    transform: translateY(-4px);
    opacity: 1;
  }
}

.footer-btn {
  width: 100vw;
  padding: 10px 16px 12px;
  border-top: 1px solid var(--glass-border);
  background: var(--brand-light);
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 10;
}

/* 快捷工具栏（横向滚动） */
.toolbar {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding: 2px 2px 10px;
  margin-bottom: 2px;
  scrollbar-width: none;
  -ms-overflow-style: none;
}
.toolbar::-webkit-scrollbar {
  display: none;
}

.tool-chip {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 12px 7px 10px;
  background: #fff;
  border: 1.5px solid var(--glass-border);
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-1);
  cursor: pointer;
  box-shadow: 0 2px 0 var(--glass-border);
  transition: transform 0.1s, box-shadow 0.1s;
}
.tool-chip:active {
  transform: translateY(2px);
  box-shadow: 0 0 0 var(--glass-border);
}
.chip-emoji {
  font-size: 16px;
  line-height: 1;
}
.chip-label {
  color: var(--chip-color, var(--text-1));
}

/* 输入框 —— 放在 footer-btn 内，toolbar 下面 */
.composer {
  width: 100%;
  box-sizing: border-box;
  display: flex;
  gap: 8px;
  padding: 8px;
  background: var(--coral);
  backdrop-filter: blur(10px);
  border: 1px solid var(--hairline);
  border-radius: 999px;
}
.composer input {
  flex: 1;
  padding: 10px 14px;
  border: 0;
  background: transparent;
  color: var(--brand-dark);
  font-size: 16px;
  outline: none;
}
.composer input::placeholder {
  color: #fff;
}
.composer button {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: 0;
  background: var(--brand-grad);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.composer button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* ─── 工具弹层（底部抽屉） ─── */
.tool-mask {
  position: fixed;
  inset: 0;
  background: rgba(60, 60, 60, 0.4);
  z-index: 50;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}
.tool-sheet {
  width: 100%;
  max-width: 420px;
  background: var(--bg-elevated);
  border-top-left-radius: 20px;
  border-top-right-radius: 20px;
  border: 2px solid var(--glass-border);
  border-bottom: none;
  padding: 16px 16px 20px;
  box-shadow: 0 -4px 0 var(--glass-border);
}
.sheet-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.sheet-emoji {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
}
.sheet-title {
  flex: 1;
  font-size: 15px;
  font-weight: 800;
  color: var(--text-1);
}
.sheet-close {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--glass-border);
  border: none;
  color: var(--text-2);
  font-size: 14px;
  cursor: pointer;
}
.sheet-photo {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 20px;
  background: var(--brand-light);
  border: 1.5px dashed var(--brand);
  border-radius: 14px;
  margin-bottom: 14px;
  color: var(--text-3);
  font-size: 13px;
  font-weight: 600;
  opacity: 0.75;
  cursor: not-allowed; /* MVP 占位，暂不开启 */
}
.photo-ic { font-size: 20px; }

.sheet-form {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 6px 6px 14px;
  background: var(--bg-app);
  border: 2px solid var(--glass-border);
  border-radius: 999px;
}
.sheet-form input {
  flex: 1;
  border: none;
  background: transparent;
  outline: none;
  font-size: 14px;
  color: var(--text-1);
  padding: 8px 0;
}
.sheet-form input::placeholder {
  color: var(--text-3);
  font-weight: 500;
}
.sheet-plus {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 2px solid var(--text-2);
  background: transparent;
  color: var(--text-1);
  font-size: 18px;
  font-weight: 900;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
}
.sheet-plus:disabled,
.sheet-send:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.sheet-send {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: none;
  background: var(--brand-grad);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 弹层进出动画 */
.sheet-enter-active,
.sheet-leave-active {
  transition: opacity 0.22s;
}
.sheet-enter-active .tool-sheet,
.sheet-leave-active .tool-sheet {
  transition: transform 0.26s cubic-bezier(0.3, 0.9, 0.3, 1);
}
.sheet-enter-from,
.sheet-leave-to {
  opacity: 0;
}
.sheet-enter-from .tool-sheet,
.sheet-leave-to .tool-sheet {
  transform: translateY(100%);
}
</style>
