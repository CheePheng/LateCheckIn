<script setup lang="ts">
import { defineAsyncComponent, onMounted, onUnmounted, ref } from "vue";
import Night from "./night/Night.vue";
import { fetchTheRealDesk } from "./night/real";

const Results = defineAsyncComponent(() => import("./results/Results.vue"));
const How = defineAsyncComponent(() => import("./how/How.vue"));
const TABS = [
  { id: "night", name: "The night" },
  { id: "results", name: "Test results" },
  { id: "how", name: "How it works" },
];

const read = () => TABS.find((tab) => location.hash === `#${tab.id}`)?.id ?? "night";
const tab = ref(read());
const turn = () => {
  tab.value = read();
  scrollTo(0, 0);
};
onMounted(() => {
  addEventListener("hashchange", turn);
  // First the page, then the 14 MB that only make it better.
  (window.requestIdleCallback ?? setTimeout)(() => fetchTheRealDesk());
});
onUnmounted(() => removeEventListener("hashchange", turn));
</script>

<template>
  <header class="top">
    <a class="name" href="#night">Late Check-in</a>
    <nav aria-label="Pages">
      <a v-for="{ id, name } in TABS" :key="id" :href="`#${id}`" :aria-current="tab === id ? 'page' : undefined">{{ name }}</a>
      <a href="https://github.com/CheePheng/LateCheckIn" target="_blank" rel="noopener">Code</a>
    </nav>
  </header>
  <KeepAlive>
    <Night v-if="tab === 'night'" />
    <Results v-else-if="tab === 'results'" />
    <How v-else />
  </KeepAlive>
</template>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: baseline; gap: 20px; padding: 18px 48px 0; }
.name { font: 800 24px/1 var(--display); color: var(--lamp); text-decoration: none; white-space: nowrap; }
nav { display: flex; gap: 26px; }
nav a { color: var(--on-night-soft); text-decoration: none; font-weight: 500; padding: 4px 0; white-space: nowrap; }
nav a:hover { color: #fff; }
nav a[aria-current] { color: var(--on-night); box-shadow: 0 2px 0 var(--lamp); }
@media (max-width: 860px) {
  .top { flex-wrap: wrap; padding: 16px 18px 0; }
  nav { gap: 18px; font-size: 15px; flex-wrap: wrap; }
}
</style>
