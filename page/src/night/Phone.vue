<script setup lang="ts">
import { nextTick, useTemplateRef, watch } from "vue";
import type { Bubble } from "./types";

const props = defineProps<{ who: string; home: string; time: string; bubbles: Bubble[]; typing?: boolean }>();
const thread = useTemplateRef("thread");
watch(
  () => [props.bubbles.length, props.typing],
  () => nextTick(() => thread.value?.scrollTo({ top: thread.value.scrollHeight })),
);
</script>

<template>
  <section class="phone" :aria-label="`The phone of ${who}`">
    <header>
      <span class="time">{{ time }}</span>
      <strong>{{ who }}</strong>
      <span class="home">{{ home }}</span>
    </header>
    <div ref="thread" class="thread" aria-live="polite">
      <p v-for="(bubble, index) in bubbles" :key="index" :class="bubble.from">{{ bubble.text }}</p>
      <p v-if="typing" class="desk typing" aria-label="The desk is writing"><i /><i /><i /></p>
    </div>
    <footer><slot /></footer>
  </section>
</template>

<style scoped>
.phone { display: flex; flex-direction: column; background: #0a1a23; border: 3px solid #2a4756; border-radius: 30px; padding: 14px 14px 16px; min-height: 420px; }
header { display: grid; grid-template-columns: 1fr auto; padding: 2px 10px 12px; border-bottom: 1px solid #21394a; }
header strong { font-weight: 600; }
.time { order: 2; font-variant-numeric: tabular-nums; color: var(--on-night-soft); }
.home { grid-column: 1 / -1; color: var(--on-night-soft); font-size: 14px; }
.thread { flex: 1; display: flex; flex-direction: column; gap: 8px; padding: 14px 4px; overflow-y: auto; max-height: 460px; }
.thread p { margin: 0; padding: 10px 14px; border-radius: 18px; max-width: 88%; font-size: 16px; line-height: 1.42; overflow-wrap: anywhere; }
.guest { align-self: flex-end; background: #2f7a8c; color: #fff; border-bottom-right-radius: 5px !important; }
.desk { align-self: flex-start; background: #f6f0e1; color: var(--ink); border-bottom-left-radius: 5px !important; }
.typing { display: flex; gap: 5px; }
.typing i { width: 7px; height: 7px; border-radius: 50%; background: #8b9aa0; animation: blink 1.1s infinite; }
.typing i:nth-child(2) { animation-delay: 0.18s; }
.typing i:nth-child(3) { animation-delay: 0.36s; }
@keyframes blink { 0%, 60%, 100% { opacity: 0.35; } 30% { opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .typing i { animation: none; } }
</style>
