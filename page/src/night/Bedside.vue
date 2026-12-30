<script setup lang="ts">
import type { ListItem } from "./types";

defineProps<{ state: "asleep" | "ringing" | "answered"; why?: string; list: ListItem[] }>();
</script>

<template>
  <div class="bedside">
    <section class="farah" :class="state" aria-live="polite">
      <h2>Farah</h2>
      <p v-if="state === 'asleep'">Asleep. The phone is silent.</p>
      <p v-else-if="state === 'ringing'"><strong>The phone rings.</strong> {{ why }}</p>
      <p v-else>Awake, and has answered.</p>
      <slot />
    </section>
    <section class="note">
      <h2>For the morning</h2>
      <p v-if="!list.length" class="empty">Nothing yet.</p>
      <ul v-else>
        <li v-for="item in list" :key="item.home + item.about"><b>{{ item.home }}</b> {{ item.about }}</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.bedside { display: grid; gap: 18px; align-content: start; }
h2 { font: 700 21px/1.1 var(--display); margin: 0 0 6px; }
.farah { border: 2px solid #2a4756; border-radius: 14px; padding: 16px 18px; }
.farah p { margin: 0; line-height: 1.45; color: var(--on-night-soft); }
.farah.ringing { background: #b8452c; border-color: #b8452c; }
.farah.ringing p, .farah.answered p { color: #fff; }
.note { background: #ffe39b; color: var(--ink); padding: 16px 18px 20px; rotate: 0.6deg; }
.note ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; }
.note li { font-size: 15px; line-height: 1.4; }
.note b { display: block; font-weight: 600; }
.empty { margin: 0; color: #6b5a26; }
</style>
