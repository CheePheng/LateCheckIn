<script setup lang="ts">
import { ref } from "vue";
import Bedside from "./night/Bedside.vue";
import Logbook from "./night/Logbook.vue";
import Phone from "./night/Phone.vue";
import type { Entry } from "./night/types";
import Street from "./street/Street.vue";

const lit = ref([7]);
const entries: Entry[] = [
  { step: "who", title: "Who is writing?", by: "code", lines: ["Rosa Lindqvist, booked in Lantern House until Tuesday. Paid. The number is the one on the booking."] },
  { step: "read", title: "What does the guest want?", by: "ai", lines: ["Get in: “The door code doesn't work, and we're outside with two tired kids.”"] },
  { step: "look", title: "Look it up", by: "code", lines: ["The lock of number 7: no battery since 23:40.", "The house book: Key box, Door, Parking."] },
  { step: "decide", title: "Decide", by: "code", strong: true, lines: ["The lock can't open, so they get the key box. Farah can sleep."] },
  { step: "write", title: "Write the answer", by: "ai", lines: ["In English, 41 words."] },
  { step: "check", title: "Check it before it goes out", by: "code", lines: ["The code 7264 stands in the house book. Nothing in it that the book doesn't say."] },
];
</script>

<template>
  <div class="scene">
    <header class="top">
      <a class="name" href="#">Late Check-in</a>
      <nav><a class="on" href="#night">The night</a><a href="#results">Test results</a><a href="#how">How it works</a><a href="https://github.com/CheePheng/LateCheckIn">Code</a></nav>
    </header>
    <div class="title">
      <h1>Nobody has to wake up for a Wi-Fi password.</h1>
      <p>Guests of twelve holiday homes write all night. This desk answers what the house book answers, keeps the door codes safe, and wakes Farah only when it can't wait.</p>
    </div>
    <Street :lit="lit" :chosen="7" :farah-awake="false" :minute="254" @choose="(h) => (lit = [h])" />
  </div>
  <main class="stage">
    <Phone who="Rosa Lindqvist" home="7 Kelp Lane, Lantern House" time="2:14" :bubbles="[{ from: 'guest', text: `The door code doesn't work, and we're outside with two tired kids.` }]" typing>
      <button class="go">Let the desk answer</button>
    </Phone>
    <Logbook :entries="entries" />
    <Bedside state="asleep" :list="[{ home: '7 Lantern House', about: 'The lock needs a new battery.' }]" />
  </main>
</template>

<style scoped>
.scene { position: relative; background: var(--sky); }
.top { display: flex; justify-content: space-between; align-items: baseline; padding: 18px 48px 0; position: relative; z-index: 1; }
.name { font: 800 24px/1 var(--display); color: var(--lamp); text-decoration: none; }
nav { display: flex; gap: 26px; }
nav a { color: var(--on-night-soft); text-decoration: none; font-weight: 500; padding: 4px 0; }
nav a.on { color: var(--on-night); box-shadow: 0 2px 0 var(--lamp); }
.title { position: absolute; top: 72px; left: 48px; max-width: 640px; z-index: 1; }
h1 { font: 700 50px/1.02 var(--display); margin: 0; letter-spacing: -0.01em; }
.title p { margin: 12px 0 0; font-size: 17px; line-height: 1.5; color: #c9d7dc; max-width: 560px; }
.stage { display: grid; grid-template-columns: 350px minmax(0, 1fr) 300px; gap: 28px; padding: 4px 48px 60px; background: var(--water); }
.go { width: 100%; border: 0; border-radius: 14px; background: var(--lamp); color: var(--ink); font-weight: 600; font-size: 17px; padding: 14px; }
</style>
