<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'outreach'"
              class="link"
              type="button"
              :data-testid="`sessions-${row.id}`"
              @click="openSessions(row)"
            >
              场次办理
            </button>
            <button
              v-if="meta.key === 'exhibition' && row.status === '已撤展'"
              class="link"
              type="button"
              :data-testid="`withdrawal-${row.id}`"
              @click="openWithdrawal(row)"
            >
              撤展记录
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="sessionActivity" class="modal-backdrop" data-testid="session-modal">
      <div class="modal modal-wide">
        <h3>场次办理 - {{ sessionActivity.活动主题 }}</h3>
        <p class="page-desc">
          活动状态：{{ sessionActivity.活动状态 }} ｜ 实际参与人数：{{ sessionActivity.参与人数 || '—' }}
        </p>
        <table class="data-table">
          <thead>
            <tr>
              <th>场次</th>
              <th>场次时间</th>
              <th>关联展品</th>
              <th>报名人数</th>
              <th>实际到场</th>
              <th>状态</th>
              <th>可办事项</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="session in sessionActivity.场次列表" :key="session.场次id" :data-testid="`session-row-${session.场次id}`">
              <td>{{ session.场次名称 }}</td>
              <td>
                {{ session.场次时间 }}
                <template v-if="session.原场次时间">
                  <br /><small class="muted-text">原场次：{{ session.原场次时间 }}</small>
                </template>
              </td>
              <td>{{ session.关联展品 || '—' }}</td>
              <td>{{ session.报名人数 }}</td>
              <td>{{ session.实际到场 ?? '—' }}</td>
              <td>{{ session.状态 }}</td>
              <td>{{ session.可办事项.join('、') || '—' }}</td>
              <td class="row-actions">
                <button
                  v-if="session.可办事项.includes('开始场次')"
                  class="link"
                  type="button"
                  :data-testid="`start-session-${session.场次id}`"
                  @click="doStartSession(session)"
                >
                  开始场次
                </button>
                <template v-if="session.可办事项.includes('保存实际到场')">
                  <input
                    v-model.number="attendanceInputs[session.场次id]"
                    class="inline-input"
                    type="number"
                    min="1"
                    placeholder="实际到场"
                    :data-testid="`attendance-input-${session.场次id}`"
                  />
                  <button
                    class="link"
                    type="button"
                    :data-testid="`save-attendance-${session.场次id}`"
                    @click="doSaveAttendance(session)"
                  >
                    保存实际到场
                  </button>
                </template>
                <template v-if="session.可办事项.includes('办理改期')">
                  <input
                    v-model="rescheduleInputs[session.场次id]"
                    class="inline-input"
                    placeholder="新场次时间"
                    :data-testid="`reschedule-input-${session.场次id}`"
                  />
                  <button
                    class="link"
                    type="button"
                    :data-testid="`reschedule-session-${session.场次id}`"
                    @click="doReschedule(session)"
                  >
                    办理改期
                  </button>
                </template>
                <span v-if="!session.可办事项.length" class="muted-text">无待办</span>
              </td>
            </tr>
            <tr v-if="!sessionActivity.场次列表.length">
              <td colspan="8" class="empty-state">该活动尚未排定场次</td>
            </tr>
          </tbody>
        </table>
        <p v-if="sessionMessage" :class="sessionError ? 'error-text' : 'ok-text'" data-testid="session-message">
          {{ sessionMessage }}
        </p>
        <div class="page-actions">
          <button class="btn" type="button" data-testid="close-sessions" @click="closeSessions">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="withdrawal" class="modal-backdrop" data-testid="withdrawal-modal">
      <div class="modal modal-wide">
        <h3>撤展记录 - {{ withdrawal.展品名称 }}</h3>
        <template v-if="withdrawal.撤展记录">
          <p class="page-desc">
            改期回执：{{ withdrawal.撤展记录.改期回执.回执编号 }} ｜
            登记日期：{{ withdrawal.撤展记录.登记日期 }} ｜
            办结状态：{{ withdrawal.撤展记录.办结状态 }}
          </p>
          <h4>影响场次（改期回执）</h4>
          <table class="data-table">
            <thead>
              <tr>
                <th>活动</th>
                <th>场次</th>
                <th>原场次时间</th>
                <th>报名人数</th>
                <th>撤展时状态</th>
                <th>回执消费</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in withdrawal.撤展记录.改期回执.影响场次" :key="`${item.活动id}-${item.场次id}`">
                <td>{{ item.活动主题 }}</td>
                <td>{{ item.场次名称 }}</td>
                <td>{{ item.原场次时间 }}</td>
                <td>{{ item.报名人数 }}</td>
                <td>{{ item.场次状态 }}</td>
                <td>{{ item.已消费 ? '已消费' : '待消费' }}</td>
              </tr>
              <tr v-if="!withdrawal.撤展记录.改期回执.影响场次.length">
                <td colspan="6" class="empty-state">没有依赖本展品的待办场次</td>
              </tr>
            </tbody>
          </table>
          <h4>撤展待办</h4>
          <table class="data-table">
            <thead>
              <tr>
                <th>活动</th>
                <th>场次</th>
                <th>事项</th>
                <th>状态</th>
                <th>办理结果</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="todo in withdrawal.撤展记录.撤展待办" :key="`${todo.活动id}-${todo.场次id}-${todo.事项}`">
                <td>{{ todo.活动主题 }}</td>
                <td>{{ todo.场次名称 }}</td>
                <td>{{ todo.事项 }}</td>
                <td>{{ todo.状态 }}</td>
                <td>{{ todo.结果 || '—' }}</td>
              </tr>
              <tr v-if="!withdrawal.撤展记录.撤展待办.length">
                <td colspan="5" class="empty-state">撤展待办为空</td>
              </tr>
            </tbody>
          </table>
        </template>
        <p v-else class="page-desc">该展品撤展时未生成改期回执。</p>
        <div class="page-actions">
          <button class="btn" type="button" data-testid="close-withdrawal" @click="withdrawal = null">关闭</button>
        </div>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  getWithdrawalRecord,
  listActivitySessions,
  listEntries,
  moduleMeta,
  rescheduleSession,
  runAction as applyAction,
  saveSessionAttendance,
  startSession,
} from '@/api/backend-service'
import type { ActivitySessions, SessionInfo, WithdrawalRecord } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const sessionActivity = ref<ActivitySessions | null>(null)
const sessionMessage = ref('')
const sessionError = ref(false)
const attendanceInputs = ref<Record<number, number>>({})
const rescheduleInputs = ref<Record<number, string>>({})
const withdrawal = ref<WithdrawalRecord | null>(null)
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function refreshSessions(activityId: number) {
  sessionActivity.value = await listActivitySessions(activityId)
}

async function openSessions(row: EntryRow) {
  sessionMessage.value = ''
  sessionError.value = false
  attendanceInputs.value = {}
  rescheduleInputs.value = {}
  try {
    await refreshSessions(Number(row.id))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '活动场次读取失败'
  }
}

function closeSessions() {
  sessionActivity.value = null
  sessionMessage.value = ''
  sessionError.value = false
}

async function handleSessionResult(result: { ok: boolean; message: string }) {
  sessionMessage.value = result.message
  sessionError.value = !result.ok
  if (!sessionActivity.value) return
  if (result.ok) {
    await refreshSessions(Number(sessionActivity.value.活动id))
    await reload()
  }
}

async function doStartSession(session: SessionInfo) {
  if (!sessionActivity.value) return
  const result = await startSession(Number(sessionActivity.value.活动id), session.场次id)
  await handleSessionResult(result)
}

async function doSaveAttendance(session: SessionInfo) {
  if (!sessionActivity.value) return
  const count = Number(attendanceInputs.value[session.场次id] ?? session.报名人数 ?? 0)
  if (!Number.isInteger(count) || count <= 0) {
    sessionMessage.value = '请先填写大于零的实际到场人数'
    sessionError.value = true
    return
  }
  const result = await saveSessionAttendance(Number(sessionActivity.value.活动id), session.场次id, count)
  await handleSessionResult(result)
}

async function doReschedule(session: SessionInfo) {
  if (!sessionActivity.value) return
  const newTime = (rescheduleInputs.value[session.场次id] ?? '').trim()
  if (!newTime) {
    sessionMessage.value = '请先填写改期后的场次时间'
    sessionError.value = true
    return
  }
  const result = await rescheduleSession(Number(sessionActivity.value.活动id), session.场次id, newTime)
  await handleSessionResult(result)
}

async function openWithdrawal(row: EntryRow) {
  try {
    withdrawal.value = await getWithdrawalRecord(Number(row.id))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '撤展记录读取失败'
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
