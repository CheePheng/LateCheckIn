<script setup lang="ts">
import type { Entry } from "./types";

defineProps<{ entries: Entry[]; working?: string }>();
</script>

<template>
  <section class="logbook" aria-label="The desk's logbook">
    <h2>What the desk does</h2>
    <ol aria-live="polite">
      <li v-for="(entry, index) in entries" :key="index" :class="[entry.by, { strong: entry.strong }]">
        <h3>{{ entry.title }}</h3>
        <span class="by">{{ entry.by === "ai" ? "AI" : "Code" }}</span>
        <p v-for="line in entry.lines" :key="line">{{ line }}</p>
      </li>
      <li v-if="working" class="working"><h3>{{ working }}</h3></li>
    </ol>
    <slot />
  </section>
</template>

<style scoped>
.logbook { background: var(--paper); color: var(--ink); border-radius: 4px 14px 14px 4px; padding: 20px 26px 22px 30px; border-left: 12px solid #7b4b3f; min-height: 420px; }
h2 { font: 700 25px/1.1 var(--display); margin: 0 0 12px; }
ol { list-style: none; margin: 0; padding: 0; }
li { display: grid; grid-template-columns: 1fr auto; column-gap: 14px; padding: 9px 0 10px; border-top: 1px solid var(--rule); }
h3 { font: 600 16px/1.35 var(--text); margin: 0; }
p { grid-column: 1; margin: 2px 0 0; font-size: 15.5px; line-height: 1.45; color: var(--ink-soft); overflow-wrap: anywhere; }
.by { grid-row: 1; grid-column: 2; align-self: start; font-size: 13px; line-height: 1.65; color: var(--ink-soft); }
.ai .by { color: #a2452c; }
.strong p { color: var(--ink); font-weight: 500; }
.working h3 { color: var(--ink-soft); font-weight: 400; }
</style>
