<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance } from 'element-plus'
import { Plus, EditPen, Lock, Search } from '@element-plus/icons-vue'
import * as usersApi from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import { formatDate, relativeTime } from '@/utils/format'
import type { Role, UserOut } from '@/types/api'

const auth = useAuthStore()
const users = ref<UserOut[]>([])
const loading = ref(false)
const keyword = ref('')
const roleFilter = ref('')
const activeFilter = ref('')
const dialogVisible = ref(false)
const isEdit = ref(false)
const formRef = ref<FormInstance>()
const form = reactive({
  id: 0,
  username: '',
  password: '',
  full_name: '',
  email: '',
  role: 'teacher' as Role,
  is_active: true,
})

const roleMeta: Record<Role, { label: string; type: 'danger' | 'primary' | 'info' }> = {
  admin: { label: '管理员', type: 'danger' },
  teacher: { label: '教师', type: 'primary' },
  student: { label: '学生', type: 'info' },
}

const stats = computed(() => ({
  total: users.value.length,
  admin: users.value.filter((user) => user.role === 'admin').length,
  teacher: users.value.filter((user) => user.role === 'teacher').length,
  active: users.value.filter((user) => user.is_active).length,
}))

async function refresh() {
  loading.value = true
  try {
    users.value = await usersApi.listUsers({
      keyword: keyword.value || undefined,
      role: roleFilter.value || undefined,
      is_active: activeFilter.value === '' ? undefined : activeFilter.value === 'true',
    })
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

function resetForm() {
  Object.assign(form, { id: 0, username: '', password: '', full_name: '', email: '', role: 'teacher', is_active: true })
}

function startCreate() {
  resetForm()
  isEdit.value = false
  dialogVisible.value = true
}

function startEdit(row: unknown) {
  const user = row as UserOut
  Object.assign(form, {
    id: user.id,
    username: user.username,
    password: '',
    full_name: user.full_name || '',
    email: user.email || '',
    role: user.role,
    is_active: user.is_active,
  })
  isEdit.value = true
  dialogVisible.value = true
}

async function save() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  if (isEdit.value) {
    await usersApi.updateUser(form.id, {
      full_name: form.full_name || null,
      email: form.email || null,
      role: form.role,
      is_active: form.is_active,
    })
    ElMessage.success('用户已更新')
  } else {
    if (form.password.length < 8) {
      ElMessage.warning('密码至少 8 位')
      return
    }
    await usersApi.createUser({
      username: form.username,
      password: form.password,
      full_name: form.full_name || null,
      email: form.email || null,
      role: form.role,
      is_active: form.is_active,
    })
    ElMessage.success('用户已创建')
  }
  dialogVisible.value = false
  await refresh()
}

async function toggleActive(row: unknown) {
  const user = row as UserOut
  await ElMessageBox.confirm(`确认${user.is_active ? '停用' : '启用'}「${user.full_name || user.username}」？`, '用户状态', { type: 'warning' })
  if (user.is_active) await usersApi.deactivateUser(user.id)
  else await usersApi.activateUser(user.id)
  ElMessage.success(`已${user.is_active ? '停用' : '启用'}`)
  await refresh()
}

async function resetPassword(row: unknown) {
  const user = row as UserOut
  const { value } = await ElMessageBox.prompt(`为「${user.full_name || user.username}」设置新密码：`, '重置密码', {
    inputType: 'password',
    inputPattern: /.{8,}/,
    inputErrorMessage: '密码至少 8 位',
  })
  await usersApi.resetUserPassword(user.id, value)
  ElMessage.success('密码已重置')
}
</script>

<template>
  <div class="page">
    <header class="page__header">
      <div>
        <div class="page__title">用户管理</div>
        <div class="page__subtitle">管理教师、学生与管理员账号，控制角色和启用状态</div>
      </div>
      <el-button type="primary" :icon="Plus" @click="startCreate">新增用户</el-button>
    </header>

    <section class="stats-grid">
      <div class="stat-card"><strong>{{ stats.total }}</strong><span>全部用户</span></div>
      <div class="stat-card"><strong>{{ stats.admin }}</strong><span>管理员</span></div>
      <div class="stat-card"><strong>{{ stats.teacher }}</strong><span>教师</span></div>
      <div class="stat-card"><strong>{{ stats.active }}</strong><span>已启用</span></div>
    </section>

    <section class="section">
      <div class="filter-bar">
        <el-input v-model="keyword" placeholder="搜索用户名 / 姓名 / 邮箱" :prefix-icon="Search" clearable style="width: 280px" @keyup.enter="refresh" />
        <el-select v-model="roleFilter" placeholder="角色" clearable style="width: 140px" @change="refresh">
          <el-option label="管理员" value="admin" />
          <el-option label="教师" value="teacher" />
          <el-option label="学生" value="student" />
        </el-select>
        <el-select v-model="activeFilter" placeholder="状态" clearable style="width: 140px" @change="refresh">
          <el-option label="已启用" value="true" />
          <el-option label="已停用" value="false" />
        </el-select>
        <el-button @click="refresh">查询</el-button>
      </div>

      <el-table :data="users" stripe v-loading="loading" style="margin-top: 12px">
        <el-table-column label="用户" min-width="220">
          <template #default="{ row }">
            <div class="user-cell">
              <span class="user-avatar" :class="`is-${row.role}`">{{ (row.full_name || row.username).charAt(0) }}</span>
              <div><div class="user-name">{{ row.full_name || row.username }}</div><div class="user-meta">@{{ row.username }} · {{ row.email || '未设置邮箱' }}</div></div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="角色" width="110">
          <template #default="{ row }"><el-tag :type="roleMeta[row.role as Role].type" size="small" effect="plain">{{ roleMeta[row.role as Role].label }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="course_count" label="课程数" width="100" align="center" />
        <el-table-column label="创建时间" width="180"><template #default="{ row }">{{ formatDate(row.created_at) }}</template></el-table-column>
        <el-table-column label="最后更新" width="130"><template #default="{ row }">{{ relativeTime(row.last_active || row.created_at) }}</template></el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><el-switch :model-value="row.is_active" :disabled="row.id === auth.user?.id" @change="toggleActive(row)" /></template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :icon="EditPen" @click="startEdit(row)" />
            <el-button link type="primary" :icon="Lock" @click="resetPassword(row)" />
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && !users.length" description="暂无用户" />
    </section>

    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑用户' : '新增用户'" width="500px">
      <el-form ref="formRef" :model="form" label-width="92px">
        <el-form-item label="用户名" required><el-input v-model="form.username" :disabled="isEdit" /></el-form-item>
        <el-form-item v-if="!isEdit" label="初始密码" required><el-input v-model="form.password" type="password" show-password /></el-form-item>
        <el-form-item label="姓名"><el-input v-model="form.full_name" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="form.email" /></el-form-item>
        <el-form-item label="角色"><el-radio-group v-model="form.role" :disabled="form.id === auth.user?.id"><el-radio-button value="teacher">教师</el-radio-button><el-radio-button value="student">学生</el-radio-button><el-radio-button value="admin">管理员</el-radio-button></el-radio-group></el-form-item>
        <el-form-item label="启用"><el-switch v-model="form.is_active" :disabled="form.id === auth.user?.id" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="dialogVisible = false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
@use '../styles/variables.scss' as *;

.stats-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }
.stat-card { display: flex; flex-direction: column; gap: 4px; padding: 16px; background: $color-bg-surface; border: 1px solid $color-border-light; border-radius: $radius-lg; }
.stat-card strong { font-size: 24px; color: $color-text-strong; }
.stat-card span { color: $color-text-secondary; font-size: 12px; }
.filter-bar { display: flex; gap: 8px; align-items: center; }
.user-cell { display: flex; gap: 10px; align-items: center; }
.user-avatar { width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: #fff; background: $color-primary; }
.user-avatar.is-admin { background: $color-warning; }
.user-avatar.is-student { background: $color-neutral-500; }
.user-name { font-weight: 500; color: $color-text-strong; }
.user-meta { font-size: 11px; color: $color-text-secondary; }
</style>
