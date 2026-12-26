<script setup lang="ts">
import { computed } from 'vue'
import type { Delivery } from './model'
const props = defineProps<{ chart: NonNullable<Delivery['chart']> }>()
const maximum = computed(() => Math.max(1, ...props.chart.points.map(p => p.value)))
</script>

<template>
      <figure>
        <figcaption>{{ chart.period }} · 单位 {{ chart.unit }}</figcaption>
        <div class="meter" v-for="(point,i) in chart.points" :key="i">
          <span>{{ point.label }}</span><progress :aria-label="point.label" :value="point.value" :max="maximum"></progress>{{ point.value }}
        </div>
        <small>来源　{{ chart.source }}</small>
      </figure>
</template>
