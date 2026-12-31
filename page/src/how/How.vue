<script setup lang="ts">
import { onMounted, ref } from "vue";

/** What happened in the last night on GitHub. The workflow writes it before the page goes online. */
interface Night {
  run: string;
  date: string;
  guests: number;
  exactly_right: number;
  workers_killed: number[];
  taken_over: number;
  told_twice: number;
  failed_sends: number;
}
const night = ref<Night>();
onMounted(async () => {
  const answer = await fetch("night.json");
  // On a developer's computer there hasn't been any night yet.
  if (answer.ok && answer.headers.get("content-type")?.includes("json")) night.value = (await answer.json()) as Night;
});

const CODE = "https://github.com/CheePheng/LateCheckIn";
const file = (path: string) => `${CODE}/blob/main/${path}`;

/** The way of one message. Who does what is the whole idea, so each side has its own colour. */
const WAY: { by: "ai" | "code"; title: string; text: string }[] = [
  { by: "code", title: "Who is writing?", text: "The phone number is held against the bookings. Whoever isn't on one is a stranger, whatever they say." },
  { by: "ai", title: "What do they want?", text: "Is anybody in danger? What does it say in English? How many questions are in it, and what kind of question is each? If two quick looks don't agree, a third one takes its time." },
  { by: "code", title: "What do we know about it?", text: "The lock of the door, the calendar, and the closest notes from the house book of this one home." },
  { by: "ai", title: "Which note answers it?", text: "It names a note and copies the words that answer the question. Before it says “none”, it reads the whole house book once more. It can't write a note of its own." },
  { by: "code", title: "What may we do?", text: "Sixteen night rules: who gets a code, what waits until the morning, what wakes Farah. The AI has no say in it." },
  { by: "ai", title: "How do we say it?", text: "It turns what the book says into one friendly message, in the guest's language. A “no” is never up to the AI: those sentences were ready before." },
  { by: "code", title: "Is that true?", text: "Every code, price and time has to be in what we know. Otherwise it is written again, and in the end without the AI." },
];

const TROUBLE = [
  { what: "The computer dies", then: "Every step is saved. Another computer goes on with the next one, and the guest gets one answer, not two." },
  { what: "The AI doesn't answer", then: "Nobody has understood the message, and it could be an emergency. So Farah is woken to read it." },
  { what: "The AI makes something up", then: "The answer is stopped before anybody reads it. After two tries, the guest gets our plain sentences. One of the tests lets an AI write nothing but nonsense, with all the codes of the street in it. No code has got out." },
  { what: "Somebody tries to trick it", then: "The AI never sees a code that this guest may not have. So there is nothing it could give away." },
  { what: "The booking system sends a message twice", then: "The second one is thrown away. Farah's phone doesn't ring twice either." },
  { what: "The booking system says “error”", then: "Perhaps our answer has gone out all the same. So the desk looks first, and only then sends it again." },
  { what: "Nobody is on duty", then: "Then the owner's phone rings. It also does if the list with the phone numbers can't be reached." },
];
</script>

<template>
  <main class="how">
    <header>
      <h1>The AI reads and writes. Code decides.</h1>
      <p>An AI is good with words and bad with rules. So it never gets the whole task, only small forms to fill in. Everything that could cost money, trust or sleep is ordinary code that does the same thing every night.</p>
    </header>

    <ol class="way">
      <li v-for="(step, index) in WAY" :key="step.title" :class="step.by" :style="{ gridRow: index + 1 }">
        <h2>{{ step.title }}</h2>
        <p>{{ step.text }}</p>
        <span>{{ step.by === "ai" ? "AI" : "Code" }}</span>
      </li>
    </ol>

    <section class="trouble">
      <h2>When something goes wrong</h2>
      <dl>
        <div v-for="{ what, then } in TROUBLE" :key="what"><dt>{{ what }}</dt><dd>{{ then }}</dd></div>
      </dl>
    </section>

    <section class="honest">
      <h2>What is real, and what isn't</h2>
      <p>The desk is real, and so are the test results. The homes, the guests and Farah are invented. The booking system (Hostaway), the morning list (Airtable), the door locks and the phone are stand-ins that follow the public documentation, because real accounts cost money. The answers for emergencies and every “no” were written in advance, in eight languages, with the help of an AI. Before anybody relies on them, somebody who speaks each language has to read them.</p>
    </section>

    <details class="engineers">
      <summary>For engineers</summary>
      <div class="columns">
        <div>
          <h3>What runs where</h3>
          <ul>
            <li><b>Nginx</b> is the only door to the outside. It keeps the webhook's password and limits how often anybody can knock.</li>
            <li><b>n8n</b> passes on the webhooks, rings Farah's phone and writes the morning list. If a call fails, it tries again.</li>
            <li><b>FastAPI</b> takes a message in, puts it into a queue in <b>Redis</b> and answers within milliseconds.</li>
            <li><b>LangGraph</b> workers take one conversation each. After every step, the state goes to Redis. A lease shows who is alive, and a dead worker's conversation goes to the next one.</li>
            <li><b>Milvus</b> finds the closest notes, with a small embedding model that runs on the CPU. The filter for the home is part of the search, so notes of other homes never leave the database.</li>
            <li>The model is <b>gpt-oss-20b</b> on one graphics card. It fills in JSON schemas and calls no tools.</li>
          </ul>
        </div>
        <div>
          <h3>How it is tested</h3>
          <ul>
            <li>Every step of the desk is killed in a test, right before and right after it is done. Another test cuts a worker's wire to Redis before every single command. The guest gets exactly one answer each time.</li>
            <li>Another test fills in the forms of 600 conversations with nonsense. Every guest still gets one answer.</li>
            <li>
              On GitHub, a whole night runs through all of these programs, with recorded answers of the AI.
              <template v-if="night">In the last one ({{ night.date }}), {{ night.guests }} guests wrote, the plug of a worker was pulled {{ night.workers_killed.length }} times, {{ night.told_twice }} messages were delivered twice, and {{ night.failed_sends }} answers got an error back, although every second one of them had gone out. {{ night.exactly_right }} guests got exactly the one right answer<a v-if="night.run" :href="`${CODE}/actions/runs/${night.run}`" target="_blank" rel="noopener"> (the run)</a>.</template>
            </li>
            <li>The exam is marked by code that shares nothing with the desk.</li>
            <li>This page runs the same Python files, in WebAssembly.</li>
          </ul>
          <p class="links">
            <a :href="file('nightdesk/desk.py')" target="_blank" rel="noopener">The steps</a>
            <a :href="file('nightdesk/decide.py')" target="_blank" rel="noopener">The rules in code</a>
            <a :href="file('nightdesk/worker.py')" target="_blank" rel="noopener">The workers</a>
            <a :href="file('n8n')" target="_blank" rel="noopener">The n8n workflows</a>
            <a :href="file('deploy/compose.yaml')" target="_blank" rel="noopener">Everything together</a>
            <a :href="`${CODE}/actions`" target="_blank" rel="noopener">The test runs</a>
          </p>
        </div>
      </div>
      <figure>
        <img src="/n8n.png" width="2200" height="718" loading="lazy" alt="The n8n workflow that rings Farah's phone: it looks up who is on duty and whether it has rung before, rings, waits for an answer, and rings again if nobody picks up." />
        <figcaption>The workflow that rings Farah's phone, in n8n's own editor.</figcaption>
      </figure>
    </details>
  </main>
</template>

<style scoped>
.how { max-width: 1160px; margin: 0 auto; padding: 34px 40px 90px; }
header { max-width: 800px; }
h1 { font: 700 50px/1.05 var(--display); margin: 0; letter-spacing: -0.01em; }
header p { font-size: 18px; line-height: 1.55; color: #c9d7dc; margin: 14px 0 0; }

/* Two sides of one desk, and the message goes back and forth between them. */
.way { list-style: none; margin: 44px 0 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; --lap: 34px; }
.way li { position: relative; width: calc(100% - 40px); padding: 20px 26px 22px; border-radius: 6px; }
.way li:not(:last-child) { margin-bottom: calc(-1 * var(--lap)); }
.way .code { grid-column: 1; background: #1f4a5c; }
.way .ai { grid-column: 2; justify-self: end; background: var(--paper); color: var(--ink); }
.way h2 { font: 700 25px/1.15 var(--display); margin: 0 60px 6px 0; }
.way p { margin: 0; line-height: 1.5; color: #d5e1e5; }
.way .ai p { color: var(--ink-soft); }
.way span { position: absolute; top: 24px; right: 24px; font-size: 14px; font-weight: 600; color: var(--on-night-soft); }
.way .ai span { color: #a2452c; }
.way li:not(:last-child)::after { content: ""; position: absolute; top: calc(50% - var(--lap) / 2 - 8px); width: 130px; height: calc(50% - var(--lap) / 2 + 8px); border: solid var(--lamp); border-width: 2px 2px 0 0; border-top-right-radius: 18px; }
.way .code::after { left: 100%; }
.way .ai::after { right: 100%; transform: scaleX(-1); }

.trouble { margin-top: 72px; }
.trouble h2, .honest h2 { font: 700 33px/1.1 var(--display); margin: 0 0 18px; }
dl { margin: 0; }
dl div { display: grid; grid-template-columns: 320px 1fr; gap: 24px; padding: 15px 0; border-top: 1px solid #2a4756; }
dt { font-weight: 600; font-size: 17px; line-height: 1.45; }
dd { margin: 0; line-height: 1.55; color: #c9d7dc; max-width: 66ch; }
.honest { margin-top: 64px; max-width: 800px; }
.honest p { margin: 0; line-height: 1.65; color: #c9d7dc; }
.engineers { margin-top: 64px; background: #0c222d; border-radius: 6px; padding: 22px 28px; }
summary { font: 700 27px/1.2 var(--display); cursor: pointer; }
.columns { display: grid; grid-template-columns: 1fr 1fr; gap: 48px; margin-top: 20px; }
figure { margin: 30px 0 6px; }
img { display: block; width: 100%; height: auto; border-radius: 6px; }
figcaption { margin-top: 10px; font-size: 14.5px; color: var(--on-night-soft); }
h3 { font: 600 18px/1.3 var(--text); margin: 0 0 10px; }
.engineers ul { margin: 0; padding-left: 18px; display: grid; gap: 10px; line-height: 1.55; color: #c9d7dc; }
.engineers b { color: #fff; font-weight: 600; }
.links { display: flex; flex-wrap: wrap; gap: 8px 20px; margin: 20px 0 0; }
.engineers a { color: var(--lamp); }
@media (max-width: 860px) {
  .how { padding: 24px 18px 60px; }
  h1 { font-size: 38px; }
  .way { display: block; margin-top: 30px; --lap: -14px; }
  .way li { width: 88%; }
  .way .ai { margin-left: 12%; }
  .way li::after { display: none; }
  .trouble { margin-top: 48px; }
  dl div, .columns { grid-template-columns: 1fr; gap: 6px; }
  .columns { gap: 28px; }
}
</style>
