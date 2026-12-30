<script setup lang="ts">
import { ref } from "vue";
import Street from "./street/Street.vue";
const lit = ref([7, 3, 10]);
</script>

<template><Street :lit="lit" :chosen="7" :farah-awake="false" :minute="254" @choose="(h) => (lit = [...lit, h])" /></template>
