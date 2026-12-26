<script setup lang="ts">
import type { TaskEvent } from './model'
import { actions, time } from './presentation'

defineProps<{ events: TaskEvent[]; preview?: string | null }>()
</script>

<template>
    <h3>关键记录</h3>
    <ol class="timeline">
      <li v-for="e in events" :key="e.version" :class="{major:e.action==='milestone'}">
        <strong>{{ actions[e.action] }}</strong>
        <small>{{ time(e.at) }} · {{ {owner:'Owner', supervisor:'主管', worker:'执行方'}[e.actor] }}
          <span v-if="e.tokenName" :title="e.tokenId">{{ e.tokenName }} · {{ e.tokenId?.slice(0,8) }}</span>
        </small>
        <p v-if="e.stage || e.detail">{{ e.stage }} {{ e.detail }}</p>
        <img v-if="e.previewPng && e.previewPng !== preview" :src="'data:image/png;base64,' + e.previewPng" alt="历史制品截图">
        <p v-if="e.artifact">{{ e.artifact }}</p><p v-if="e.next">{{ e.next }}</p>
        <p v-if="e.action==='assign'">{{ e.agent }} · {{ e.sessionId }} · {{ e.workspace }} {{ e.codexProjectId }}</p>
        <p v-if="e.workerTokenId">执行方 Token ID　{{ e.workerTokenId }}</p>
        <p v-if="e.approval">{{ e.approval.kind }} · {{ e.approval.id }}<br>{{ e.approval.detail }} → {{ e.approval.resume }}</p>
        <details v-if="e.delivery"><summary>{{ e.delivery.result }}</summary>
          <p>{{ e.delivery.work }}</p><p>{{ e.delivery.artifact }}</p><p>{{ e.delivery.verification }}</p>
          <p>{{ e.delivery.limits }}</p><p>{{ e.delivery.value }}</p>
        </details>
        <p v-if="e.report">V{{ e.report.version }} · {{ e.report.summary }}</p>
      </li>
    </ol>
</template>
