<script setup lang="ts">
import { computed, ref, shallowRef } from "vue";
import earlier from "../data/earlier-exams.json";
import exam from "../data/exam.json";
import { HOMES } from "../homes";
import { real } from "../night/real";
import Conversation from "./Conversation.vue";
import { type Case, KINDS, MISTAKES, floors, right } from "./exam";
import Houses from "./Houses.vue";

const FILES = "https://github.com/CheePheng/LateCheckIn/blob/main/exam";
const cases = exam as Case[];
const all = floors(cases);
const score = { desk: right(cases, "desk"), plain: right(cases, "plain") };
const EXAMS = [
  { ...earlier[0]!, what: "The first one. It showed that the AI had to understand too much at once." },
  { ...earlier[1]!, what: "The second one. It showed that nobody had told the AI what its forms look like. Now it sees them, and so does the chatbot." },
  { ...score, what: "The third one, up there." },
];
/** It begins with a conversation that shows what the code is for: the desk is right, and the chatbot lets somebody sleep in the smoke. */
const telling = cases.find((one) => one.desk.right && one.kind === "danger" && !one.plain.wake);
const chosen = ref((telling ?? cases.find((one) => one.desk.right && !one.plain.right) ?? cases[0]!).id);
const one = computed(() => cases.find((other) => other.id === chosen.value)!);

const again = shallowRef<Record<string, boolean>>();
const running = ref(false);
const seconds = ref(0);
const count = computed(() => Object.values(again.value ?? {}).filter(Boolean).length);

async function sitAgain() {
  running.value = true;
  again.value = {};
  const began = performance.now();
  await real.value!.sitTheExam(({ id, right }) => (again.value = { ...again.value, [id]: right }));
  seconds.value = Math.round((performance.now() - began) / 1000);
  running.value = false;
}
</script>

<template>
  <main class="results">
    <header>
      <h1>120 conversations it had never seen</h1>
      <p>
        Another AI, which didn't know this desk, made up 120 conversations with guests, in eight languages and full of traps. The desk got one try.
        So did a plain chatbot: the same AI model, the same house books and the same rules, but without the code around it.
      </p>
    </header>

    <div class="scores">
      <p class="score desk"><strong>{{ score.desk }}</strong> of {{ cases.length }} right<span>The night desk</span></p>
      <p class="hint">Every window is one conversation. A light means that the answer was right. Click on one to read it.</p>
      <p class="score plain"><strong>{{ score.plain }}</strong> of {{ cases.length }} right<span>A plain chatbot</span></p>
    </div>
    <Houses :floors="all" :chosen="chosen" :again="again" @choose="chosen = $event" />
    <Conversation :one="one" :name="KINDS[one.kind]!" :home="`Home: ${one.home} ${HOMES[one.home - 1]}.`" />

    <section class="more">
      <div>
        <h2>What went wrong</h2>
        <table>
          <thead><tr><th></th><th>Desk</th><th>Chatbot</th></tr></thead>
          <tbody>
            <tr v-for="{ title, count: howMany } in MISTAKES" :key="title">
              <th>{{ title }}</th><td>{{ howMany(cases, "desk") }}</td><td>{{ howMany(cases, "plain") }}</td>
            </tr>
          </tbody>
        </table>
        <p class="small">One wrong answer can stand in more than one line.</p>
      </div>
      <div>
        <h2>This was the third exam</h2>
        <table>
          <thead><tr><th></th><th>Desk</th><th>Chatbot</th></tr></thead>
          <tbody>
            <tr v-for="one in EXAMS" :key="one.what"><th>{{ one.what }}</th><td>{{ one.desk }}</td><td>{{ one.plain }}</td></tr>
          </tbody>
        </table>
        <p>After the first two, the desk was repaired. But an exam that you have learned from is worth nothing. So each time, 120 new conversations were written, and their fingerprint was put on record before the desk saw them. All three exams took place on 31 December 2026, on a computer with one graphics card.</p>
        <p class="links">
          <a :href="`${FILES}/exam-3.yaml`" target="_blank" rel="noopener">All 120 conversations</a>
          <a :href="`${FILES}/grade.py`" target="_blank" rel="noopener">The code that marks them</a>
          <a :href="`${FILES}/README.md`" target="_blank" rel="noopener">The rules of the exam</a>
        </p>
      </div>
    </section>

    <section v-if="real" class="again">
      <div>
        <h2>Don't believe it? Let the desk sit the exam again, here</h2>
        <p>All of its Python code runs in your browser. Only the AI's answers are recorded, because the AI needs a graphics card.</p>
      </div>
      <button :disabled="running" @click="sitAgain">{{ running ? `${Object.keys(again ?? {}).length} of ${cases.length} done` : "Sit the exam again" }}</button>
      <p v-if="again && !running" role="status">
        <b>{{ count }} of {{ cases.length }} right, in {{ seconds }} seconds.</b>
        {{ count === score.desk ? "The same as on that night." : "That isn't what the desk got on that night. Please tell me about it." }}
      </p>
    </section>
  </main>
</template>

<style scoped>
.results { max-width: 1240px; margin: 0 auto; padding: 34px 40px 80px; }
header { max-width: 800px; }
h1 { font: 700 50px/1.05 var(--display); margin: 0; letter-spacing: -0.01em; }
header p { font-size: 18px; line-height: 1.55; color: #c9d7dc; margin: 14px 0 0; }
.scores { display: grid; grid-template-columns: minmax(0, 1fr) 270px minmax(0, 1fr); align-items: end; margin-top: 34px; }
.score { margin: 0; font-size: 18px; line-height: 1.4; }
.score strong { font: 800 72px/0.9 var(--display); margin-right: 6px; }
.score span { display: block; color: var(--on-night-soft); margin-top: 6px; }
.score.desk { text-align: right; }
.score.desk strong { color: var(--lamp); }
.hint { margin: 0; padding: 0 16px; text-align: center; font-size: 15px; line-height: 1.45; color: var(--on-night-soft); }
.conversation { margin-top: 34px; }
.more { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 56px; margin-top: 60px; }
h2 { font: 700 29px/1.15 var(--display); margin: 0 0 14px; }
.more p { line-height: 1.6; color: #c9d7dc; margin: 0 0 12px; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; font-weight: 400; line-height: 1.4; }
thead th { color: var(--on-night-soft); font-size: 14px; text-align: right; }
td { text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; width: 84px; }
tbody th, td { padding: 10px 0; border-top: 1px solid #2a4756; }
.more .small { font-size: 14px; color: var(--on-night-soft); }
.more table + p { margin-top: 14px; }
.links { display: flex; flex-wrap: wrap; gap: 6px 22px; }
.links a { color: var(--lamp); }
.again { display: grid; grid-template-columns: 1fr auto; gap: 8px 40px; align-items: center; margin-top: 56px; padding: 26px 30px; background: #1b4252; border-radius: 6px; }
.again h2 { margin: 0 0 6px; }
.again p { margin: 0; line-height: 1.55; color: #d5e1e5; }
.again button { border: 0; border-radius: 12px; background: var(--lamp); color: var(--ink); font-weight: 600; padding: 14px 22px; min-width: 210px; }
.again button:disabled { background: #6d8a94; cursor: default; }
@media (max-width: 960px) {
  .results { padding: 24px 18px 60px; }
  h1 { font-size: 38px; }
  .scores { grid-template-columns: 1fr 1fr; gap: 18px; }
  .score.desk { text-align: left; }
  .score strong { display: block; font-size: 60px; }
  .hint { grid-row: 2; grid-column: 1 / -1; padding: 0; text-align: left; }
  .more, .again { grid-template-columns: 1fr; gap: 36px; }
  .again { gap: 18px; padding: 22px 20px; }
}
</style>
