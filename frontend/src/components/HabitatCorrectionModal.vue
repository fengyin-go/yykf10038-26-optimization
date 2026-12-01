<template>
  <div class="modal-backdrop" data-testid="habitat-correction-modal">
    <div class="modal">
      <h3>评估气象更正联 · {{ row.评估区域 }}</h3>

      <template v-if="filing">
        <section class="correction-section">
          <h4>签档结果</h4>
          <dl class="correction-grid">
            <dt>当前状态</dt><dd>{{ filing.status }}</dd>
            <dt>补核状态</dt><dd data-testid="filing-recheck-status">{{ filing.补核状态 }}</dd>
            <dt>实际被接受的值</dt><dd data-testid="filing-accepted">{{ filing.实际被接受的值 }}</dd>
            <dt>存档订正值</dt><dd>{{ filing.存档订正值 ?? '—' }}</dd>
          </dl>
        </section>

        <section v-if="filing.送审手簿页" class="correction-section">
          <h4>送审时的雨量手簿页</h4>
          <dl class="correction-grid">
            <dt>手簿页码</dt><dd>{{ filing.送审手簿页.手簿页码 }}</dd>
            <dt>雨量筒</dt><dd>{{ filing.送审手簿页.雨量筒 }}</dd>
            <dt>测雨时段</dt><dd>{{ filing.送审手簿页.测雨时段 }}</dd>
            <dt>抄表人</dt><dd>{{ filing.送审手簿页.抄表人 }}</dd>
            <dt>送审雨量</dt><dd>{{ filing.送审手簿页.送审雨量 }}</dd>
            <dt>页面状态</dt><dd>{{ filing.送审手簿页.页面状态 }}</dd>
          </dl>
        </section>

        <section v-if="filing.关联更正联?.length" class="correction-section">
          <h4>关联更正联</h4>
          <p v-for="slip in filing.关联更正联" :key="slip.更正联编号" class="slip-line">
            {{ slip.更正联编号 }}（{{ slip.status }}）：{{ slip.原抄录雨量 }} → {{ slip.订正雨量 }} · {{ slip.提交来源 }}
          </p>
        </section>

        <section v-if="filing.补核单?.length" class="correction-section">
          <h4>补核单</h4>
          <p v-for="order in filing.补核单" :key="order.补核单编号" class="slip-line">
            {{ order.补核单编号 }} · {{ order.状态 }} · 开立 {{ order.开立时间 }}
          </p>
        </section>

        <section v-if="canHandle" class="correction-section">
          <h4>办理</h4>
          <div class="page-actions">
            <button class="btn primary" type="button" data-testid="handle-archive" @click="handle('归档保存')">
              归档保存（采用订正雨量）
            </button>
            <button class="btn" type="button" data-testid="handle-recheck" @click="handle('补核')">
              补核（待现场核查）
            </button>
          </div>
        </section>
      </template>

      <section v-else class="correction-section">
        <h4>签认雨量手簿页</h4>
        <p class="page-desc">该评估记录尚未签认雨量手簿页；签认后签档可翻到送审时的手簿页。</p>
        <form class="correction-form" @submit.prevent="submitSignoff">
          <label>
            <span>气象记录（含雨量手簿页）</span>
            <select v-model.number="signoffMetId" data-testid="signoff-met">
              <option v-for="met in metOptions" :key="met.id" :value="Number(met.id)">
                {{ met.记录站点 }} · {{ met.雨量手簿?.手簿页码 }} · {{ met.雨量手簿?.抄录雨量 }}
              </option>
            </select>
          </label>
          <button class="btn primary" data-testid="signoff-submit" type="submit">签认手簿页</button>
        </form>
      </section>

      <p v-if="message" :class="okFlag ? '' : 'error-text'" data-testid="habitat-correction-message">{{ message }}</p>
      <div class="page-actions">
        <button class="btn" type="button" data-testid="habitat-correction-close" @click="$emit('close')">关闭</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  handleHabitatCorrection,
  listEntries,
  loadFilingResult,
  signoffRainfall,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ row: EntryRow }>()
const emit = defineEmits<{ close: []; changed: [] }>()

const filing = ref<any>(null)
const metOptions = ref<EntryRow[]>([])
const signoffMetId = ref<number>(0)
const message = ref('')
const okFlag = ref(true)

const canHandle = computed(
  () =>
    filing.value &&
    Array.isArray(filing.value.关联更正联) &&
    filing.value.关联更正联.some((s: any) => s.status === '已复签') &&
    filing.value.补核状态 !== '已办结',
)

async function reload() {
  const payload = await loadFilingResult(Number(props.row.id))
  if (!payload.ok) {
    filing.value = null
    message.value = payload.message
    return
  }
  filing.value = payload.filing
}

async function handle(disposition: string) {
  const payload = await handleHabitatCorrection(Number(props.row.id), disposition)
  okFlag.value = payload.ok
  message.value = payload.message
  if (payload.ok) {
    await reload()
    emit('changed')
  }
}

async function submitSignoff() {
  if (!signoffMetId.value) return
  const payload = await signoffRainfall(Number(props.row.id), signoffMetId.value)
  okFlag.value = payload.ok
  message.value = payload.message
  if (payload.ok) {
    await reload()
    emit('changed')
  }
}

onMounted(async () => {
  await reload()
  if (!filing.value) {
    const payload = await listEntries('meteorology')
    metOptions.value = payload.items.filter((item) => item.雨量手簿)
    if (metOptions.value.length) signoffMetId.value = Number(metOptions.value[0].id)
  }
})
</script>
