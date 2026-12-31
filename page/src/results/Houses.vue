<script setup lang="ts">
import type { Case, Floor, Who } from "./exam";

/** Two houses at night, and every window is one conversation. A light means that it was answered right. */
const props = defineProps<{ floors: Floor[]; chosen: string; again?: Record<string, boolean> }>();
const emit = defineEmits<{ choose: [id: string] }>();

const isRight = (one: Case, who: Who) => (who === "desk" && props.again ? props.again[one.id] : one[who].right);
const count = (floor: Floor, who: Who) => floor.cases.filter((one) => one[who].right).length;
const label = (one: Case, who: Who, floor: Floor) => `${floor.name}, ${one.at}: ${who === "desk" ? "the desk" : "the chatbot"} was ${one[who].right ? "right" : "wrong"}`;

/** Within a floor, the arrow keys go from window to window. So the Tab key doesn't have to stop 240 times. */
function walk(event: KeyboardEvent) {
  const window = event.currentTarget as HTMLElement;
  const next = { ArrowRight: window.nextElementSibling, ArrowLeft: window.previousElementSibling }[event.key];
  if (!next) return;
  event.preventDefault();
  (next as HTMLElement).focus();
}
</script>

<template>
  <div class="houses">
    <div v-for="who in ['desk', 'plain'] as const" :key="who" class="roof" :class="who" aria-hidden="true" />
    <template v-for="(floor, level) in floors" :key="floor.kind">
      <div class="kind" :style="{ '--row': level + 2 }">
        <b>{{ count(floor, "desk") }}</b>
        <span>{{ floor.name }}</span>
        <b>{{ count(floor, "plain") }}</b>
      </div>
      <div v-for="who in ['desk', 'plain'] as const" :key="who" class="floor" :class="who" :style="{ '--row': level + 2 }" role="group" :aria-label="`${floor.name}: ${count(floor, who)} of ${floor.cases.length} right`">
        <button
          v-for="(one, index) in who === 'desk' ? [...floor.cases].reverse() : floor.cases"
          :key="one.id"
          :class="{ lit: isRight(one, who), waits: who === 'desk' && again && !(one.id in again), chosen: one.id === chosen }"
          :tabindex="index === (who === 'desk' ? floor.cases.length - 1 : 0) || one.id === chosen ? 0 : -1"
          :aria-label="label(one, who, floor)"
          :aria-pressed="one.id === chosen"
          @click="emit('choose', one.id)"
          @keydown="walk"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.houses { display: grid; grid-template-columns: minmax(0, 1fr) 270px minmax(0, 1fr); }
.kind, .floor { grid-row: var(--row); }
.roof { grid-row: 1; height: 30px; background: #0c222d; clip-path: polygon(26px 0, calc(100% - 26px) 0, 100% 100%, 0 100%); margin: 0 -14px; }
.desk { grid-column: 1; }
.plain { grid-column: 3; }
.kind { grid-column: 2; display: grid; grid-template-columns: 30px 1fr 30px; align-items: center; text-align: center; padding: 0 16px; font-size: 15px; line-height: 1.25; }
.kind b { font-weight: 600; font-variant-numeric: tabular-nums; }
.kind b:first-child { color: var(--lamp); }
.floor { display: flex; gap: 5px; align-items: center; padding: 6px 16px; background: #55707a; box-shadow: inset 0 -1px #ffffff1a; }
.floor.desk { justify-content: flex-end; }
.floor.plain { background: #46545e; }
.floor button { flex: 0 1 26px; min-width: 0; height: 24px; padding: 0; border: 0; border-radius: 2px; background: #14262f; transition: background 0.25s; }
.floor button.lit { background: #ffd36e; }
.floor button.waits { background: #2c4550; }
.floor button:hover { box-shadow: 0 0 0 2px #fff8; }
.floor button.chosen { box-shadow: 0 0 0 3px #fff; }
@media (max-width: 860px) {
  .houses { display: block; }
  .roof { display: none; }
  .kind { grid-template-columns: 1fr auto auto; gap: 14px; text-align: left; padding: 14px 2px 6px; font-size: 16px; }
  .kind span { grid-row: 1; grid-column: 1; }
  .floor { padding: 6px 8px; }
  .floor.desk { flex-direction: row-reverse; border-radius: 4px 4px 0 0; }
  .floor.plain { border-radius: 0 0 4px 4px; }
}
@media (prefers-reduced-motion: reduce) { .floor button { transition: none; } }
</style>
