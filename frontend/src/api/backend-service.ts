import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

/** 宣传教育活动场次：状态 + 负责人当前实际可办事项 */
export type SessionInfo = {
  场次id: number
  场次名称: string
  场次时间: string
  关联展品: string
  报名人数: number
  实际到场: number | null
  状态: string
  可办事项: string[]
  原场次时间?: string
  改期回执?: string
}

export type ActivitySessions = {
  活动id: number
  活动主题: string
  活动状态: string
  参与人数: number | string
  场次列表: SessionInfo[]
}

/** 展出管理撤展记录：场次改期回执 + 撤展待办 */
export type WithdrawalRecord = {
  展品id: number
  展品名称: string
  展出地点: string
  展出状态: string
  撤展记录: {
    登记日期: string
    办结状态: string
    改期回执: {
      回执编号: string
      展品名称: string
      登记日期: string
      影响场次: {
        活动id: number
        活动主题: string
        场次id: number
        场次名称: string
        原场次时间: string
        报名人数: number
        场次状态: string
        已消费: boolean
      }[]
    }
    撤展待办: {
      活动id: number
      活动主题: string
      场次id: number
      场次名称: string
      事项: string
      状态: string
      结果: string
    }[]
  } | null
}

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

export async function listActivitySessions(activityId: number): Promise<ActivitySessions> {
  const response = await request(`/api/cross/outreach-sessions/${activityId}`)
  if (!response.ok) throw new Error('活动场次读取失败')
  return await response.json()
}

export async function startSession(activityId: number, sessionId: number): Promise<ActionResult> {
  const response = await request(`/api/cross/outreach-sessions/${activityId}/${sessionId}/start`, {
    method: 'POST',
    body: '{}',
  })
  return await response.json()
}

export async function saveSessionAttendance(
  activityId: number,
  sessionId: number,
  count: number,
): Promise<ActionResult> {
  const response = await request(`/api/cross/outreach-sessions/${activityId}/${sessionId}/attendance`, {
    method: 'POST',
    body: JSON.stringify({ count }),
  })
  return await response.json()
}

export async function rescheduleSession(
  activityId: number,
  sessionId: number,
  newTime: string,
): Promise<ActionResult> {
  const response = await request(`/api/cross/outreach-sessions/${activityId}/${sessionId}/reschedule`, {
    method: 'POST',
    body: JSON.stringify({ new_time: newTime }),
  })
  return await response.json()
}

export async function getWithdrawalRecord(exhibitId: number): Promise<WithdrawalRecord> {
  const response = await request(`/api/cross/exhibition-withdrawal/${exhibitId}`)
  if (!response.ok) throw new Error('撤展记录读取失败')
  return await response.json()
}
