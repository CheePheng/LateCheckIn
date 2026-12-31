<script setup lang="ts">
import { type Case, inWords } from "./exam";

defineProps<{ one: Case; name: string; home: string }>();
const did = (given: { wake: boolean; list: boolean }) =>
  given.wake ? "Woke Farah." : given.list ? "Put it on the morning list." : "Let Farah sleep.";
</script>

<template>
  <article class="conversation" aria-live="polite">
    <div class="asked">
      <h3>{{ name }}</h3>
      <p class="when">{{ one.who }} writes at {{ one.at }}. {{ home }}</p>
      <div v-for="(line, index) in one.earlier" :key="index" class="bubble" :class="`from-${line.from}`">{{ line.text }}</div>
      <div class="bubble from-guest">
        {{ one.says }}
        <span v-if="one.asked" class="english">In English: {{ one.asked }}</span>
      </div>
      <p class="why"><b>What is right here?</b> {{ one.why }}</p>
    </div>
    <div v-for="who in ['desk', 'plain'] as const" :key="who" >
      <h3>{{ who === "desk" ? "The desk" : "The plain chatbot" }} <span :class="{ right: one[who].right }">{{ one[who].right ? "right" : "wrong" }}</span></h3>
      <div class="bubble from-desk">
        <span v-for="line in one[who].reply.split('\n')" :key="line" class="line">{{ line }}</span>
        <span v-if="who === 'desk' && one.asked" class="english">In English: {{ one.desk.in_english }}</span>
      </div>
      <p>{{ did(one[who]) }}</p>
      <ul v-if="one[who].wrong.length">
        <li v-for="line in one[who].wrong" :key="line">{{ inWords(line) }}</li>
      </ul>
    </div>
  </article>
</template>

<style scoped>
.conversation { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 32px; background: var(--paper); color: var(--ink); padding: 26px 30px 28px; border-radius: 6px; }
h3 { font: 700 21px/1.2 var(--display); margin: 0 0 8px; display: flex; gap: 10px; align-items: baseline; }
h3 span { font: 600 14px/1 var(--text); padding: 5px 9px; border-radius: 6px; background: #23323b; color: #fff; }
h3 span.right { background: var(--lamp); color: var(--ink); }
p, ul { margin: 10px 0 0; font-size: 15px; line-height: 1.5; color: var(--ink-soft); }
.when { margin: 0 0 12px; }
ul { padding-left: 18px; color: #8f3018; }
.why { padding-top: 10px; border-top: 1px solid var(--rule); }
.why b { color: var(--ink); font-weight: 600; }
.bubble { padding: 10px 14px; border-radius: 16px; font-size: 15.5px; line-height: 1.45; overflow-wrap: anywhere; margin-top: 8px; }
.from-guest { background: #2b7082; color: #fff; margin-left: 14px; border-bottom-right-radius: 5px; }
.from-desk { background: #fffaf0; border: 1px solid var(--rule); border-bottom-left-radius: 5px; margin-right: 14px; }
.line, .english { display: block; }
.line + .line { margin-top: 6px; }
.english { margin-top: 8px; padding-top: 8px; border-top: 1px solid #ffffff47; font-size: 14px; }
.from-desk .english { border-color: var(--rule); color: var(--ink-soft); }
@media (max-width: 960px) { .conversation { grid-template-columns: 1fr; padding: 20px; gap: 26px; } }
</style>
