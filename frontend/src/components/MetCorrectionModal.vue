<template>
  <div class="modal-backdrop" data-testid="met-correction-modal">
    <div class="modal">
      <h3>评估气象更正联 · {{ row.记录站点 }}</h3>

      <section v-if="logbook" class="correction-section">
        <h4>原手簿（{{ logbook.页面状态 }}）</h4>
        <dl class="correction-grid">
          <dt>手簿页码</dt><dd>{{ logbook.手簿页码 }}</dd>
          <dt>雨量筒</dt><dd>{{ logbook.雨量筒 }}</dd>
          <dt>测雨时段</dt><dd>{{ logbook.测雨时段 }}</dd>
          <dt>抄表人</dt><dd>{{ logbook.抄表人 }}</dd>
          <dt>抄录雨量</dt><dd>{{ logbook.抄录雨量 }}</dd>
          <dt>当前存档雨量</dt><dd data-testid="archive-rain">{{ archiveRain }}</dd>
        </dl>
      </section>
      <p v-else class="error-text">该记录没有雨量手簿页，不能出具更正联。</p>

      <section v-if="logbook" class="correction-section">
        <h4>出具更正联</h4>
        <form class="correction-form" @submit.prevent="submitIssue">
          <label>
            <span>订正雨量</span>
            <input v-model="issueForm.订正雨量" data-testid="issue-corrected" placeholder="如 12.0mm" required />
          </label>
          <label>
            <span>提交来源</span>
            <select v-model="issueForm.提交来源" data-testid="issue-source">
              <option>气象台</option>
              <option>值班室</option>
            </select>
          </label>
          <label>
            <span>更正联编号（留空自动生成）</span>
            <input v-model="issueForm.更正联编号" data-testid="issue-code" placeholder="MWC-2026-…" />
          </label>
          <button class="btn primary" data-testid="issue-submit" type="submit">出具更正联</button>
        </form>
        <form class="correction-form" @submit.prevent="submitRewrite">
          <label>
            <span>把订正值填进旧手簿抄录栏（混合证据，应被拦截）</span>
            <input v-model="rewriteValue" data-testid="rewrite-value" placeholder="如 12.0mm" />
          </label>
          <button class="btn ghost" data-testid="rewrite-submit" type="submit">试填原页</button>
        </form>
      </section>

      <section v-if="corrections.length" class="correction-section">
        <h4>订正条目（可反查受影响地块）</h4>
        <article v-for="slip in corrections" :key="slip.id" class="slip-card" :data-testid="`slip-${slip.id}`">
          <header class="slip-head">
            <strong>{{ slip.更正联编号 }}</strong>
            <span>{{ slip.原抄录雨量 }} → {{ slip.订正雨量 }}</span>
            <span>{{ slip.提交来源 }} · {{ slip.提交时间 }}</span>
            <span class="slip-status">{{ slip.status }}</span>
            <button
              v-if="slip.status === '待复签'"
              class="btn"
              type="button"
              :data-testid="`countersign-${slip.id}`"
              @click="countersign(slip)"
            >
              复签生效
            </button>
          </header>
          <p v-if="slip.受影响地块?.length" class="slip-line">
            在用雨量：
            <span v-for="plot in slip.受影响地块" :key="plot.habitat_id" class="plot-chip">
              {{ plot.评估区域 }}（在用 {{ plot.在用雨量 }} · {{ plot.补核状态 }}）
            </span>
          </p>
          <p v-if="slip.待补核地块?.length" class="error-text">
            待补核地块：{{ slip.待补核地块.map((p: any) => p.评估区域).join('、') }}
          </p>
        </article>
      </section>

      <section v-if="adoption.length" class="correction-section">
        <h4>原手簿与地块采用对照</h4>
        <table class="data-table">
          <thead>
            <tr><th>地块</th><th>送审雨量</th><th>在用雨量</th><th>补核状态</th><th>补核单</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in adoption" :key="`${item.更正联编号}-${item.habitat_id}`">
              <td>{{ item.评估区域 }}</td>
              <td>{{ item.送审雨量 }}</td>
              <td>{{ item.在用雨量 }}</td>
              <td>{{ item.补核状态 }}</td>
              <td>{{ item.补核单编号 || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <p v-if="message" :class="okFlag ? '' : 'error-text'" data-testid="correction-message">{{ message }}</p>
      <div class="page-actions">
        <button class="btn" type="button" data-testid="correction-close" @click="$emit('close')">关闭</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  countersignCorrection,
  issueMetCorrection,
  listMetCorrections,
  rewriteLogbookPage,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ row: EntryRow }>()
const emit = defineEmits<{ close: []; changed: [] }>()

const logbook = computed(() => (props.row.雨量手簿 ?? null) as Record<string, string> | null)
const archiveRain = ref(String(props.row.降水量 ?? '—'))
const corrections = ref<any[]>([])
const adoption = ref<any[]>([])
const message = ref('')
const okFlag = ref(true)
const rewriteValue = ref('')
const issueForm = reactive({ 订正雨量: '', 提交来源: '气象台', 更正联编号: '' })

async function reload() {
  const payload = await listMetCorrections(Number(props.row.id))
  if (!payload.ok) {
    okFlag.value = false
    message.value = payload.message
    return
  }
  corrections.value = payload.corrections ?? []
  adoption.value = payload.地块采用对照 ?? []
  archiveRain.value = payload.存档雨量 ?? archiveRain.value
}

async function submitIssue() {
  const values: Record<string, string> = {
    订正雨量: issueForm.订正雨量,
    提交来源: issueForm.提交来源,
  }
  if (issueForm.更正联编号.trim()) values.更正联编号 = issueForm.更正联编号.trim()
  const payload = await issueMetCorrection(Number(props.row.id), values)
  okFlag.value = payload.ok
  message.value = payload.message
  if (payload.ok) {
    issueForm.订正雨量 = ''
    issueForm.更正联编号 = ''
    await reload()
    emit('changed')
  }
}

async function countersign(slip: any) {
  const payload = await countersignCorrection(Number(slip.id), '气象台值班长')
  okFlag.value = payload.ok
  message.value = payload.message
  if (payload.ok) {
    await reload()
    emit('changed')
  }
}

async function submitRewrite() {
  if (!rewriteValue.value.trim()) return
  const payload = await rewriteLogbookPage(Number(props.row.id), rewriteValue.value.trim())
  okFlag.value = payload.ok
  message.value = payload.message
}

onMounted(reload)
</script>
