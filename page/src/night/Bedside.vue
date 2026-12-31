<script setup lang="ts">
defineProps<{ ringing: string; answered: string; waiting: boolean; answers: string[]; home: string; list: string[] }>();
defineEmits<{ answer: [text: string] }>();
</script>

<template>
  <div class="bedside">
    <section class="farah" :class="{ ringing: ringing && !answered }" aria-live="polite">
      <h2>Farah</h2>
      <p v-if="!ringing">Asleep. The phone is silent.</p>
      <template v-else-if="!answered">
        <p><strong>The phone rings.</strong> {{ ringing }}</p>
        <div v-if="waiting" class="answers">
          <p>You are Farah now. What do you say?</p>
          <button v-for="answer in answers" :key="answer" @click="$emit('answer', answer)">{{ answer }}</button>
        </div>
      </template>
      <p v-else>Awake, and has said: “{{ answered }}”</p>
    </section>
    <section class="note">
      <h2>For the morning</h2>
      <p v-if="!list.length">Nothing yet.</p>
      <ul v-else>
        <li v-for="line in list" :key="line"><b>{{ home }}</b>{{ line }}</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.bedside { display: grid; gap: 18px; align-content: start; }
h2 { font: 700 21px/1.1 var(--display); margin: 0 0 6px; }
.farah { border: 2px solid #2a4756; border-radius: 14px; padding: 16px 18px; transition: background 0.3s; }
.farah p { margin: 0; line-height: 1.45; color: var(--on-night-soft); overflow-wrap: anywhere; }
.ringing { background: #a63d26; border-color: #a63d26; }
.ringing p { color: #fff; }
.answers { display: grid; gap: 8px; margin-top: 14px; }
.answers button { border: 0; border-radius: 12px; background: #fff5dc; color: var(--ink); padding: 10px 14px; text-align: left; line-height: 1.4; }
.answers button:hover { background: var(--lamp); }
.note { background: #ffe39b; color: var(--ink); padding: 16px 18px 20px; rotate: 0.6deg; }
.note p { margin: 0; color: #6b5a26; }
.note ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; }
.note li { font-size: 15px; line-height: 1.4; overflow-wrap: anywhere; }
.note b { display: block; font-weight: 600; }
@media (prefers-reduced-motion: reduce) { .farah { transition: none; } }
</style>
