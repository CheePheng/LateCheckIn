<script setup lang="ts">
import { computed, nextTick, useTemplateRef } from "vue";
import recorded from "../data/scenes.json";
import { HOMES } from "../homes";
import Street from "../street/Street.vue";
import Bedside from "./Bedside.vue";
import Logbook from "./Logbook.vue";
import { useNight } from "./night";
import Phone from "./Phone.vue";
import { loading } from "./real";
import type { Scene } from "./types";

const scenes = recorded as Scene[];
const night = useNight(scenes);
const { scene, status, entries, working, list, ringing, farah, bubbles, isReal } = night;

const clock = computed(() => scene.value.at.replace(/^0/, ""));
/** Minutes since 22:00, for the sky above the street. */
const minute = computed(() => ((Number(scene.value.at.slice(0, 2)) + 2) % 24) * 60 + Number(scene.value.at.slice(3)));
const next = computed(() => scenes[(scenes.indexOf(scene.value) + 1) % scenes.length]!);
const answers = computed(() => scene.value.endings.map((ending) => ending.farah).filter(Boolean));
const stage = useTemplateRef("stage");

async function play(id: string) {
  night.choose(id);
  await nextTick();
  const top = stage.value!.getBoundingClientRect().top;
  if (top < 0 || top > innerHeight * 0.7) stage.value!.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  void night.start();
}

/** Whoever clicks on a home sees what happens there tonight. */
function visit(home: number) {
  const there = scenes.filter((one) => one.home === home);
  if (there.length) void play(there[(there.indexOf(scene.value) + 1) % there.length]!.id);
}
</script>

<template>
  <div class="scene">
    <div class="title">
      <h1>Nobody has to wake up for a Wi-Fi password</h1>
      <p>Guests of twelve holiday homes write all night, in eight languages. This desk answers what the house book knows, keeps the door codes safe, and wakes Farah only when it can't wait.</p>
    </div>
    <Street :lit="[scene.home]" :chosen="scene.home" :busy="scenes.map((one) => one.home)" :farah-awake="!!ringing" :minute="minute" @choose="visit" />
  </div>

  <main ref="stage" class="stage">
    <Phone :who="scene.who" :home="`${scene.who === 'A stranger' ? 'Writes about' : 'Booked'} ${HOMES[scene.home - 1]}, number ${scene.home}`" :time="clock" :bubbles="bubbles" :typing="status === 'working'">
      <button v-if="status === 'ready'" class="go" @click="night.start()">Let the desk answer</button>
      <template v-else-if="status === 'working'">
        <button class="plug" @click="night.pullThePlug()">Pull the plug</button>
        <p>What if the computer dies right now?</p>
      </template>
      <template v-else-if="status === 'dead'">
        <p><b>This computer is dead.</b> What it had finished is saved.</p>
        <button class="go" @click="night.goOn()">Let another one take over</button>
      </template>
      <p v-else-if="status === 'waits'">Farah's phone is ringing. What Farah says is up to you.</p>
      <template v-else>
        <button class="go" @click="play(next.id)">What if {{ next.ask }}</button>
        <button class="again" @click="play(scene.id)">Once more</button>
      </template>
    </Phone>

    <Logbook :entries="entries" :working="working" empty="Each step will stand here, and who did it: the AI, or code. The AI reads and writes. What may be said, and whether somebody has to get up, is decided by code.">
      <p v-if="status === 'done'" class="watch">{{ scene.watch }}</p>
      <p class="source">
        {{ isReal ? "This is the real desk. Its code runs in your browser, and only the AI's answers are recorded." : loading ? "This is a recording of the desk. The real one is still loading." : "This is a recording of the desk." }}
      </p>
    </Logbook>

    <Bedside :ringing="ringing" :answered="farah" :waiting="status === 'waits'" :answers="answers" :home="`${scene.home} ${HOMES[scene.home - 1]}`" :list="list" @answer="night.farahSays" />
  </main>

  <section class="what-if">
    <h2>What happens if…</h2>
    <ul>
      <li v-for="one in scenes" :key="one.id"><button :class="{ on: one === scene }" :aria-pressed="one === scene" @click="play(one.id)">{{ one.after ? "…" : "" }}{{ one.ask }}</button></li>
    </ul>
  </section>
</template>

<style scoped>
/* The street gets lower with the window, but the headline doesn't. So on a small laptop there is more sky, and no text on the roofs. */
.scene { position: relative; background: var(--sky); padding-top: max(0px, 242px - 17.7vw); }
.title { position: absolute; top: 26px; left: 48px; max-width: 640px; z-index: 1; }
h1 { font: 700 50px/1.02 var(--display); margin: 0; letter-spacing: -0.01em; }
.title p { margin: 12px 0 0; font-size: 17px; line-height: 1.5; color: #c9d7dc; max-width: 560px; }
.stage { display: grid; grid-template-columns: 350px minmax(0, 1fr) 300px; align-items: start; gap: 28px; padding: 6px 48px 40px; background: var(--water); scroll-margin-top: 12px; }
.stage > :first-child { position: sticky; top: 16px; }
.go, .plug, .again { width: 100%; border: 0; border-radius: 14px; background: var(--lamp); color: var(--ink); font-weight: 600; font-size: 17px; line-height: 1.3; padding: 13px 14px; }
.go:hover { background: #ffe08f; }
.plug { background: none; border: 2px solid #c96a50; color: #ffb9a3; }
.plug:hover { background: #a63d26; border-color: #a63d26; color: #fff; }
.again { background: none; color: var(--on-night-soft); font-weight: 500; padding: 10px 0 0; font-size: 15px; }
.again:hover { color: #fff; }
.phone p { margin: 8px 4px 0; font-size: 14.5px; line-height: 1.45; color: var(--on-night-soft); text-align: center; }
.phone b { color: #fff; }
.phone p + .go { margin-top: 10px; }
.watch { margin: 14px 0 0; padding: 14px 0 0; border-top: 2px solid var(--ink); font: 700 20px/1.35 var(--display); }
.source { margin: 16px 0 0; font-size: 13.5px; color: var(--ink-soft); }
.what-if { padding: 10px 48px 70px; background: var(--water); }
h2 { font: 700 29px/1.1 var(--display); margin: 0 0 16px; }
ul { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 10px; }
li button { border: 0; border-radius: 10px; background: #1b4252; color: var(--on-night); padding: 11px 16px; font-size: 16px; }
li button:hover { background: #24566a; }
li button.on { background: var(--on-night); color: var(--ink); }
@media (max-width: 1180px) {
  .stage { grid-template-columns: 330px minmax(0, 1fr); }
  .stage > :last-child { grid-column: 1 / -1; grid-template-columns: 1fr 1fr; }
}
@media (max-width: 860px) {
  .scene { padding-top: 0; }
  .title { position: static; padding: 18px 18px 0; }
  h1 { font-size: 36px; }
  .title p { font-size: 16px; }
  .stage { grid-template-columns: 1fr; padding: 6px 14px 30px; gap: 18px; }
  .stage > :first-child { position: static; }
  .stage > :last-child { grid-template-columns: 1fr; grid-row: 2; }
  .what-if { padding: 6px 18px 50px; }
}
</style>
