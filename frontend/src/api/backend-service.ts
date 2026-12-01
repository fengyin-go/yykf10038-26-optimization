import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// --- 跨模块联动 API ---

export async function loadCrossDashboard(): Promise<any> {
  const response = await request('/api/cross/dashboard')
  if (!response.ok) throw new Error('跨模块看板读取失败')
  return await response.json()
}

export async function loadRouteObservations(routeId: number): Promise<any> {
  const response = await request(`/api/cross/route/${routeId}/observations`)
  if (!response.ok) throw new Error('路线关联观测加载失败')
  return await response.json()
}

export async function loadRouteIllegalClues(routeId: number): Promise<any> {
  const response = await request(`/api/cross/route/${routeId}/illegal-clues`)
  if (!response.ok) throw new Error('路线关联线索加载失败')
  return await response.json()
}

export async function loadReportSummary(reportId: number): Promise<any> {
  const response = await request(`/api/cross/report/${reportId}/summary`)
  if (!response.ok) throw new Error('报告汇总加载失败')
  return await response.json()
}

// --- 评估气象更正联 API ---

export async function listMetCorrections(metId: number): Promise<any> {
  const response = await request(`/api/meteorology/${metId}/corrections`)
  return await response.json()
}

export async function issueMetCorrection(
  metId: number,
  values: Record<string, string>,
): Promise<any> {
  const response = await request(`/api/meteorology/${metId}/corrections`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await response.json()
}

export async function rewriteLogbookPage(metId: number, value: string): Promise<any> {
  const response = await request(`/api/meteorology/${metId}/logbook-rewrite`, {
    method: 'POST',
    body: JSON.stringify({ 抄录雨量: value }),
  })
  return await response.json()
}

export async function countersignCorrection(slipId: number, reviewer: string): Promise<any> {
  const response = await request(`/api/met-correction/${slipId}/countersign`, {
    method: 'POST',
    body: JSON.stringify({ 复签人: reviewer }),
  })
  return await response.json()
}

export async function loadPendingRechecks(): Promise<any> {
  const response = await request('/api/met-correction/pending-rechecks')
  return await response.json()
}

export async function loadFilingResult(habId: number): Promise<any> {
  const response = await request(`/api/habitat/${habId}/filing-result`)
  return await response.json()
}

export async function signoffRainfall(habId: number, metRecordId: number): Promise<any> {
  const response = await request(`/api/habitat/${habId}/rainfall-signoff`, {
    method: 'POST',
    body: JSON.stringify({ met_record_id: metRecordId }),
  })
  return await response.json()
}

export async function handleHabitatCorrection(
  habId: number,
  disposition: string,
  code?: string,
): Promise<any> {
  const response = await request(`/api/habitat/${habId}/correction-handling`, {
    method: 'POST',
    body: JSON.stringify({ 处置: disposition, 更正联编号: code ?? null }),
  })
  return await response.json()
}
