<script setup lang="ts">
import { computed } from "vue";

/** Kelp Lane at night. A home's windows light up when its guest writes, and go dark again when everything is fine. */
const props = defineProps<{ lit: number[]; chosen?: number; busy: number[]; farahAwake?: boolean; minute: number }>();
const emit = defineEmits<{ choose: [home: number] }>();

/** Where each home stands: its left edge, its width, and its name for people who can't see the picture. */
const HOMES = [
  [28, 114, "Heron House"], [160, 92, "The Net Loft"], [262, 100, "Saltbox"], [378, 84, "Pelican Flat"], [478, 100, "Anchor Cottage"],
  [592, 144, "Driftwood"], [756, 112, "Lantern House"], [886, 96, "The Boathouse"], [996, 62, "Seagrass Studio"],
  [1072, 144, "Mangrove House"], [1232, 86, "Captain's Rest"], [1332, 88, "Tide House"],
] as const;

const awake = (home: number) => props.lit.includes(home);
/** 0 in the middle of the night, 1 in the morning. The night begins at 22:00 and ends at 8:00. */
const morning = computed(() => Math.min(1, Math.max(0, (props.minute - 420) / 150)));
</script>

<template>
  <svg class="street" viewBox="0 -62 1440 516" role="group" aria-label="Kelp Lane at night, twelve holiday homes" :style="{ '--morning': morning }">
    <g class="sky-things">
      <circle class="moon" cx="1246" cy="56" r="30" />
      <circle class="moon-bite" cx="1234" cy="48" r="27" />
      <g class="stars">
        <circle v-for="[x, y, r] in [[742, 134, 1.3], [798, -12, 1.4], [858, 40, 1.8], [936, -34, 1.2], [1050, 14, 1.3], [1130, 130, 1.2], [1372, 150, 1.5], [1034, 92, 1.1], [1340, -18, 1.6], [1172, -28, 1.3], [704, 34, 1.2], [1404, 52, 1.2]]" :key="x" :cx="x" :cy="y" :r="r" />
      </g>
    </g>

    <path class="hill far" d="M0 330 C180 250 330 262 520 300 S860 180 1010 176 S1290 268 1440 250 V400 H0Z" />
    <path class="hill" d="M0 372 C240 316 420 330 640 352 S1120 300 1440 336 V400 H0Z" />

    <g class="farah" :class="{ awake: farahAwake }">
      <path class="wall" d="M958 178 v-34 h44 v34z" />
      <path class="roof" d="M950 146 l30 -24 l30 24z" />
      <rect class="window" x="966" y="153" width="11" height="13" />
      <path class="wall" d="M986 178 v-22 h9 v22z" style="fill: var(--door-1)" />
      <text x="980" y="113">Farah</text>
    </g>

    <rect class="quay" x="0" y="380" width="1440" height="26" />
    <rect class="water" x="0" y="406" width="1440" height="50" />
    <g class="ripples">
      <path d="M40 430h90M210 446h140M420 436h60M560 448h120M960 442h150M1180 432h70M1300 446h110" />
    </g>

    <!-- 1 Heron House: two gateposts, a heron on the roof -->
    <g class="home w1" :class="{ awake: awake(1), chosen: chosen === 1 }">
      <path class="wall" d="M34 380V276h100v104z" /><path class="roof" d="M24 278l60-52 60 52z" />
      <rect class="window" x="46" y="294" width="18" height="24" /><rect class="window" x="75" y="294" width="18" height="24" /><rect class="window" x="104" y="294" width="18" height="24" />
      <rect class="door" x="74" y="336" width="20" height="44" /><path class="trim" d="M28 380v-26M140 380v-26" stroke-width="7" />
      <path class="line" d="M84 226v-14M88 226v-14M80 212c6-5 14-3 14 3-2 4-10 4-14-3zM82 211c-6-4-4-14 1-16l-9 3" />
    </g>
    <!-- 2 The Net Loft: a stair outside, nets on the wall -->
    <g class="home w2" :class="{ awake: awake(2), chosen: chosen === 2 }">
      <path class="wall" d="M166 380V258h60v122z" /><path class="roof" d="M158 260l12-32 26-18 26 18 12 32z" />
      <circle class="window" cx="196" cy="240" r="9" /><rect class="window" x="180" y="280" width="32" height="20" />
      <rect class="door" x="206" y="318" width="18" height="30" /><path class="line" d="M226 348h10l20 32M232 356h9M238 365h9M244 374h9M256 380v-32l-20-30" />
      <path class="line thin" d="M168 312l26 26M168 324l22 22M168 336l14 14M196 310l-26 26M196 322l-24 24" />
    </g>
    <!-- 3 Saltbox: one long roof, a bench beside the door -->
    <g class="home w3" :class="{ awake: awake(3), chosen: chosen === 3 }">
      <path class="wall" d="M268 380V276l36-34 54 72v66z" /><path class="roof line-roof" d="M260 284l44-42 62 82" />
      <rect class="window" x="282" y="284" width="18" height="22" /><rect class="window" x="312" y="300" width="18" height="18" /><rect class="window" x="330" y="336" width="16" height="16" />
      <rect class="door" x="284" y="336" width="19" height="44" /><path class="trim" d="M308 368h20M311 368v12M325 368v12" stroke-width="4" />
    </g>
    <!-- 4 Pelican Flat: the second floor of a block -->
    <g class="home w4" :class="{ awake: awake(4), chosen: chosen === 4 }">
      <path class="wall" d="M382 380V196h76v184z" /><path class="trim" d="M376 196h88M382 242h76M382 288h76M382 334h76" stroke-width="3" />
      <rect class="window" x="394" y="256" width="20" height="22" /><rect class="window" x="426" y="256" width="20" height="22" />
      <rect class="window other" x="394" y="210" width="20" height="22" /><rect class="window other" x="426" y="210" width="20" height="22" /><rect class="window other" x="394" y="302" width="20" height="22" /><rect class="window other" x="426" y="302" width="20" height="22" />
      <rect class="door" x="411" y="342" width="20" height="38" />
    </g>
    <!-- 5 Anchor Cottage: a low roof, an anchor -->
    <g class="home w5" :class="{ awake: awake(5), chosen: chosen === 5 }">
      <path class="trim" d="M546 296v-30" stroke-width="11" /><path class="wall" d="M484 380v-62h88v62z" /><path class="roof" d="M472 322c8-26 20-46 34-48h44c14 2 26 22 34 48z" />
      <rect class="window" x="494" y="332" width="20" height="20" /><rect class="window" x="546" y="332" width="18" height="20" />
      <rect class="door" x="521" y="338" width="18" height="42" /><path class="line" d="M528 286v20M523 291h10M519 299c2 9 16 9 18 0" />
    </g>
    <!-- 6 Driftwood: wide, a garage and a terrace -->
    <g class="home w6" :class="{ awake: awake(6), chosen: chosen === 6 }">
      <path class="wall" d="M598 380v-88h132v88z" /><path class="roof" d="M588 294l24-36h104l24 36z" />
      <rect class="window" x="610" y="306" width="22" height="22" /><rect class="window" x="642" y="306" width="22" height="22" /><rect class="window" x="700" y="306" width="18" height="22" />
      <path class="trim" d="M606 380v-36h36v36M606 352h36M606 361h36M606 370h36" stroke-width="2.5" fill="none" /><rect class="door" x="654" y="340" width="19" height="40" />
      <path class="line" d="M684 380v-46h50v46M708 380v-46" />
    </g>
    <!-- 7 Lantern House: the lantern, the garden gate, the meter cupboard -->
    <g class="home w7" :class="{ awake: awake(7), chosen: chosen === 7 }">
      <path class="wall" d="M762 380V270h84v110z" /><path class="roof" d="M752 274l52-68 52 68z" />
      <rect class="window" x="794" y="236" width="20" height="22" /><rect class="window" x="774" y="288" width="18" height="24" /><rect class="window" x="816" y="288" width="18" height="24" />
      <rect class="door" x="794" y="334" width="20" height="46" /><path class="line" d="M824 336v5h8" /><rect class="lantern" x="829" y="341" width="7" height="10" />
      <path class="line" d="M850 380v-22h22v22M857 358v22M864 358v22" /><rect class="trim-fill" x="874" y="360" width="9" height="20" />
    </g>
    <!-- 8 The Boathouse: on posts above the water, with a jetty -->
    <g class="home w8" :class="{ awake: awake(8), chosen: chosen === 8 }">
      <path class="trim" d="M898 378v44M932 378v44M966 378v44" stroke-width="5" /><path class="wall" d="M892 380v-60h80v60z" /><path class="roof" d="M884 324c4-34 22-48 48-48s44 14 48 48z" />
      <rect class="window" x="904" y="334" width="18" height="18" /><rect class="window" x="942" y="334" width="18" height="18" /><circle class="window" cx="932" cy="304" r="8" />
      <rect class="door" x="924" y="346" width="16" height="34" /><path class="trim" d="M972 394h34M984 394v26M1002 394v26" stroke-width="4" />
    </g>
    <!-- 9 Seagrass Studio: grass on the roof, a big flowerpot -->
    <g class="home w9" :class="{ awake: awake(9), chosen: chosen === 9 }">
      <path class="wall" d="M1002 380v-54h50v54z" /><path class="roof" d="M996 328v-9h62v9z" />
      <path class="line grass" d="M1002 319l-3-9M1010 319l2-11M1018 319l-2-8M1027 319l3-11M1036 319l-2-9M1045 319l3-10M1052 319l1-7" />
      <rect class="window" x="1010" y="338" width="16" height="18" /><rect class="door" x="1032" y="342" width="14" height="38" /><path class="trim-fill" d="M1056 380l-2-12h12l-2 12z" /><path class="line grass" d="M1060 368c-6-8-8-8-9-14M1060 368v-16M1060 368c5-8 8-9 9-13" />
    </g>
    <!-- 10 Mangrove House: the big one, a tree and a pool -->
    <g class="home w10" :class="{ awake: awake(10), chosen: chosen === 10 }">
      <path class="line grass" d="M1206 380v-64M1206 346c-8-6-12-16-12-22M1206 336c6-4 10-12 12-20" stroke-width="5" /><path class="tree" d="M1180 316c-6-24 8-40 26-40s34 14 28 40c-14 8-40 8-54 0z" />
      <path class="wall" d="M1078 380V268h110v112z" /><path class="roof" d="M1068 272l26-34h78l26 34z" />
      <rect class="window" x="1090" y="282" width="18" height="22" /><rect class="window" x="1124" y="282" width="18" height="22" /><rect class="window" x="1158" y="282" width="18" height="22" /><rect class="window" x="1090" y="324" width="18" height="22" /><rect class="window" x="1158" y="324" width="18" height="22" />
      <rect class="door" x="1123" y="330" width="22" height="50" /><path class="pool" d="M1150 388h52l-5 9h-42z" />
    </g>
    <!-- 11 Captain's Rest: round windows, a wheel, shutters -->
    <g class="home w11" :class="{ awake: awake(11), chosen: chosen === 11 }">
      <path class="wall" d="M1240 380v-94h70v94z" /><path class="roof" d="M1232 290l10-30 33-20 33 20 10 30z" />
      <circle class="window" cx="1258" cy="306" r="10" /><circle class="window" cx="1292" cy="306" r="10" /><circle class="window" cx="1275" cy="268" r="8" />
      <rect class="door" x="1266" y="336" width="18" height="44" /><circle class="line" cx="1300" cy="350" r="7" fill="none" /><path class="line thin" d="M1300 341v18M1291 350h18M1294 344l12 12M1306 344l-12 12" />
    </g>
    <!-- 12 Tide House: three floors and a roof terrace -->
    <g class="home w12" :class="{ awake: awake(12), chosen: chosen === 12 }">
      <path class="wall" d="M1340 380V226h70v154z" /><path class="line" d="M1336 226v-16h78v16M1350 226v-16M1364 226v-16M1378 226v-16M1392 226v-16" /><path class="trim" d="M1340 276h70M1340 326h70" stroke-width="3" />
      <rect class="window" x="1350" y="240" width="18" height="24" /><rect class="window" x="1382" y="240" width="18" height="24" /><rect class="window" x="1350" y="290" width="18" height="24" /><rect class="window" x="1382" y="290" width="18" height="24" /><rect class="window" x="1384" y="340" width="16" height="16" />
      <rect class="door" x="1354" y="338" width="18" height="42" /><path class="trim" d="M1422 380v-22" stroke-width="6" />
    </g>

    <!-- The light in the water, and a place to click for each home -->
    <g v-for="([x, width, name], index) in HOMES" :key="name">
      <path class="reflection" :class="{ on: awake(index + 1) }" :d="`M${x + width * 0.3} 414h${width * 0.4}M${x + width * 0.22} 428h${width * 0.5}M${x + width * 0.36} 442h${width * 0.3}M${x + width * 0.28} 458h${width * 0.38}`" />
      <text class="number" :x="index === 9 ? 1130 : x + width / 2" y="398">{{ index + 1 }}</text>
      <rect v-if="busy.includes(index + 1)" class="hit" :x="x" y="190" :width="width" height="214" tabindex="0" role="button" :aria-label="`${index + 1} Kelp Lane, ${name}`" @click="emit('choose', index + 1)" @keydown.enter="emit('choose', index + 1)" @keydown.space.prevent="emit('choose', index + 1)" />
    </g>
  </svg>
</template>

<style scoped>
.street { display: block; width: 100%; height: auto; --dusk: calc(1 - var(--morning)); }
.moon { fill: #f4e6c0; opacity: calc(0.25 + 0.75 * var(--dusk)); }
.moon-bite { fill: var(--sky); }
.stars { fill: #dfe9ee; opacity: calc(0.8 * var(--dusk)); }
.hill { fill: var(--hill-near); }
.hill.far { fill: var(--hill-far); }
.quay { fill: var(--quay); }
.water { fill: var(--water); }
.ripples { stroke: var(--ripple); stroke-width: 2; stroke-linecap: round; fill: none; }
.wall { fill: var(--wall); }
.roof { fill: var(--roof); }
.line-roof { fill: none; stroke: var(--roof); stroke-width: 11; stroke-linejoin: round; stroke-linecap: round; }
.door { fill: var(--door); }
.trim { stroke: var(--roof); fill: none; }
.trim-fill { fill: var(--roof); }
.line { stroke: var(--line); stroke-width: 2.4; fill: none; stroke-linecap: round; stroke-linejoin: round; }
.thin { stroke-width: 1.2; }
.grass { stroke: var(--leaf); }
.tree { fill: var(--leaf); }
.pool { fill: #4aa3b5; }
.lantern { fill: #f7b955; }
.window { fill: var(--pane); transition: fill 0.5s; }
.awake .window:not(.other), .farah.awake .window { fill: #ffd36e; }
.farah .wall { fill: var(--wall-farah); }
.farah .roof { fill: var(--hill-near); }
.farah text { fill: var(--on-night-soft); font: 500 15px var(--text); text-anchor: middle; }
.farah.awake text { fill: #ffd36e; }
.number { fill: var(--on-night-soft); font: 600 13px var(--text); text-anchor: middle; }
.reflection { stroke: #ffd36e; stroke-width: 4; stroke-linecap: round; opacity: 0; transition: opacity 0.6s; }
.reflection.on { opacity: 0.55; }
.hit { fill: transparent; cursor: pointer; outline-offset: -3px; }
.hit:focus-visible { outline: 3px solid #ffd36e; }
.chosen .wall { stroke: #ffd36e; stroke-width: 2.5; }
.w1 { --wall: #48606b; --door: #c4553d; } .w2 { --wall: #6b5a4c; --door: #d9a441; } .w3 { --wall: #7c8a86; --door: #2e5d73; }
.w4 { --wall: #7a5a52; --door: #e0c08a; } .w5 { --wall: #8a8f85; --door: #35657a; } .w6 { --wall: #5d574f; --door: #b9743f; }
.w7 { --wall: #55707a; --door: #d0603f; } .w8 { --wall: #7b4b3f; --door: #d8c9a6; } .w9 { --wall: #6f7f6a; --door: #d9a441; }
.w10 { --wall: #6a6f86; --door: #c4553d; } .w11 { --wall: #4c5a66; --door: #cfa75a; } .w12 { --wall: #86807a; --door: #35657a; }
/* On a phone the whole street is as wide as a hand, so its letters have to be larger. */
@media (max-width: 860px) {
  .number { font-size: 32px; transform: translateY(5px); }
  .farah text { font-size: 40px; }
}
@media (prefers-reduced-motion: reduce) { .window, .reflection { transition: none; } }
</style>
