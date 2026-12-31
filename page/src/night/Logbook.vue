<script setup lang="ts">
import type { Entry } from "./types";

defineProps<{ entries: Entry[]; working: string[]; empty: string }>();
</script>

<template>
  <section class="logbook" aria-label="The desk's logbook">
    <h2>What the desk does</h2>
    <p v-if="!entries.length && !working.length" class="empty">{{ empty }}</p>
    <ol v-else aria-live="polite">
      <li v-for="(entry, index) in entries" :key="index" :class="[entry.by, entry.step]">
        <h3>{{ entry.title }}</h3>
        <span class="by">{{ entry.by === "ai" ? "AI" : "Code" }}</span>
        <p v-for="line in entry.lines" :key="line">{{ line }}</p>
      </li>
      <li v-for="title in working" :key="title" class="working"><h3>{{ title }}</h3></li>
    </ol>
    <slot />
  </section>
</template>

<style scoped>
.logbook { background: var(--paper); color: var(--ink); border-radius: 4px 14px 14px 4px; padding: 20px 26px 22px 30px; border-left: 12px solid #7b4b3f; min-height: 330px; }
h2 { font: 700 25px/1.1 var(--display); margin: 0 0 12px; }
.empty { margin: 0; padding-top: 14px; border-top: 1px solid var(--rule); color: var(--ink-soft); line-height: 1.55; max-width: 52ch; }
ol { list-style: none; margin: 0; padding: 0; }
li { display: grid; grid-template-columns: 1fr auto; column-gap: 14px; padding: 8px 0 9px; border-top: 1px solid var(--rule); }
h3 { font: 600 16px/1.35 var(--text); margin: 0; }
li p { grid-column: 1; margin: 2px 0 0; font-size: 15px; line-height: 1.45; color: var(--ink-soft); overflow-wrap: anywhere; }
.by { grid-row: 1; grid-column: 2; align-self: start; font-size: 13px; line-height: 1.65; color: var(--ink-soft); }
.ai .by { color: #a2452c; font-weight: 600; }
.decide { background: #ffe9ad; margin: 0 -12px; padding-inline: 12px; }
.decide p { color: var(--ink); }
.working h3 { color: var(--ink-soft); font-weight: 400; }
.working h3::after { content: "…"; }
</style>
