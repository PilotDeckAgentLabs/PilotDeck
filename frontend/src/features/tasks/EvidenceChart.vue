<script setup lang="ts">
import { computed } from 'vue'
import type { Delivery } from './model'
const props = defineProps<{ chart: NonNullable<Delivery['chart']> }>()
const maximum = computed(() => Math.max(1, ...props.chart.points.map(p => p.value)))
</script>

<template>
  <figure class="evidence-chart">
    <figcaption>
      <strong>{{ chart.period }}</strong>
      <small>单位 {{ chart.unit }}</small>
    </figcaption>
    <div class="series">
      <div class="meter" v-for="(point,index) in chart.points" :key="index">
        <span>{{ point.label }}</span>
        <progress :aria-label="point.label" :aria-valuetext="point.value + ' ' + chart.unit"
          :value="point.value" :max="maximum"></progress>
        <b>{{ point.value }}</b>
      </div>
    </div>
    <small>来源　{{ chart.source }}</small>
  </figure>
</template>

<style scoped>
.evidence-chart figcaption { display: flex; align-items: baseline; justify-content: space-between; gap: 8px }
.evidence-chart figcaption small { font-weight: 500 }
.series {
  display: grid; grid-template-columns: minmax(0,28%) minmax(0,1fr) fit-content(34%);
  align-items: center; gap: 12px; margin: 16px 0; font-size: 13px;
}
.series .meter { display: contents; font-variant-numeric: tabular-nums }
.meter b { text-align: right; font-weight: 650 }
.meter progress { min-width: 0; height: 9px }
.evidence-chart > small { display: block; padding-top: 10px; border-top: 1px solid var(--border-color) }
@media (max-width: 480px) {
  .series { column-gap: 9px }
}
@media print {
  figure.evidence-chart { padding-inline: 0; background: transparent }
  .evidence-chart :is(strong,small,b) { color: inherit }
}
</style>
