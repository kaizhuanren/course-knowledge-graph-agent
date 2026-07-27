<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance } from 'element-plus'
import { Check, Plus, Promotion, Search, View } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useCourseStore } from '@/stores/course'
import { formatDate } from '@/utils/format'
import type { CourseCreate, CourseOut } from '@/types/api'
import * as graphApi from '@/api/graph'

const courses = useCourseStore()
const router = useRouter()

const keyword = ref('')
const visibilityFilter = ref<string>('')
const loading = computed(() => courses.loading)

const dialogVisible = ref(false)
const formRef = ref<FormInstance>()
const form = reactive<CourseCreate>({
  course_code: '',
  course_name: '',
  subject: '',
  description: '',
  visibility: 'private',
})

const filtered = computed(() => {
  return courses.courses.filter((c) => {
    const matchKw =
      !keyword.value ||
      c.course_name.includes(keyword.value) ||
      c.course_code.toLowerCase().includes(keyword.value.toLowerCase())
    const matchVis = !visibilityFilter.value || c.visibility === visibilityFilter.value
    return matchKw && matchVis
  })
})

onMounted(() => {
  courses.fetchCourses()
})

function resetForm() {
  Object.assign(form, {
    course_code: '',
    course_name: '',
    subject: '',
    description: '',
    visibility: 'private',
  })
}

async function submit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  const created = await courses.createCourse({ ...form })
  ElMessage.success(`已创建课程：${created.course_name}`)
  dialogVisible.value = false
  resetForm()
  router.push(`/courses/${created.id}`)
}

async function removeCourse(course: CourseOut) {
  await ElMessageBox.confirm(`确认删除课程「${course.course_name}」？此操作不可恢复。`, '删除课程', {
    type: 'warning',
  })
  await courses.removeCourse(course.id)
  ElMessage.success('已删除')
}

async function removeCourseRow(row: unknown) {
  await removeCourse(row as CourseOut)
}

async function approveCourseVersion(course: CourseOut) {
  if (!course.review_version_id) return
  await ElMessageBox.confirm(
    `确认通过「${course.course_name}」当前版本的全部待审核内容？`,
    '审核通过',
    { type: 'warning', confirmButtonText: '确认通过' },
  )
  const result = await graphApi.approveGraphVersion(course.id, course.review_version_id)
  ElMessage.success(
    result.approved_total
      ? `审核完成，共通过 ${result.approved_total} 项`
      : '当前版本没有剩余待审核项',
  )
  await courses.fetchCourses()
}

async function publishCourseVersion(course: CourseOut) {
  if (!course.review_version_id) return
  await ElMessageBox.confirm(
    `确认发布「${course.course_name}」的 ${course.review_version_code || '当前版本'}？`,
    '发布图谱',
    { type: 'warning', confirmButtonText: '确认发布' },
  )
  await graphApi.publishGraph(course.id, course.review_version_id)
  ElMessage.success('图谱版本已发布')
  await courses.fetchCourses()
}

function approveCourseVersionRow(row: unknown) {
  return approveCourseVersion(row as CourseOut)
}

function publishCourseVersionRow(row: unknown) {
  return publishCourseVersion(row as CourseOut)
}
</script>

<template>
  <div class="page">
    <header class="page__header">
      <div>
        <div class="page__title">课程</div>
        <div class="page__subtitle">管理课程资源，启动构建与审核流程</div>
      </div>
      <div class="page__actions">
        <el-button type="primary" :icon="Plus" @click="dialogVisible = true">新建课程</el-button>
      </div>
    </header>

    <section class="section">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索课程名称 / 代码"
          :prefix-icon="Search"
          clearable
          style="width: 280px"
        />
        <el-select v-model="visibilityFilter" placeholder="可见性" clearable style="width: 140px">
          <el-option label="私有" value="private" />
          <el-option label="公开" value="public" />
          <el-option label="团队" value="team" />
        </el-select>
      </div>

      <el-table :data="filtered" v-loading="loading" stripe style="margin-top: 12px">
        <el-table-column prop="course_name" label="课程名称" min-width="180" />
        <el-table-column prop="course_code" label="代码" width="120" />
        <el-table-column prop="subject" label="学科" width="120" />
        <el-table-column label="可见性" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.visibility }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="当前版本" width="110">
          <template #default="{ row }">
            <span class="muted">{{ row.review_version_code || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <StatusTag :status="row.workflow_status || 'draft'" />
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="180">
          <template #default="{ row }">{{ formatDate(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="330" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :icon="View" @click="router.push(`/courses/${row.id}`)">
              进入
            </el-button>
            <el-button
              v-if="['draft', 'waiting_review'].includes(row.workflow_status)"
              link
              :icon="Check"
              @click="approveCourseVersionRow(row)"
            >
              审核通过
            </el-button>
            <el-button
              v-if="['draft', 'waiting_review'].includes(row.workflow_status)"
              link
              type="success"
              :icon="Promotion"
              @click="publishCourseVersionRow(row)"
            >
              发布
            </el-button>
            <el-popconfirm title="确认删除该课程？" @confirm="removeCourseRow(row)">
              <template #reference>
                <el-button link type="danger">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!filtered.length" description="暂无课程，点击右上角新建" />
    </section>

    <el-dialog v-model="dialogVisible" title="新建课程" width="520px">
      <el-form ref="formRef" :model="form" label-width="92px">
        <el-form-item label="课程代码" required>
          <el-input v-model="form.course_code" placeholder="例如 DS-101" />
        </el-form-item>
        <el-form-item label="课程名称" required>
          <el-input v-model="form.course_name" placeholder="例如 数据结构" />
        </el-form-item>
        <el-form-item label="学科">
          <el-input v-model="form.subject" placeholder="如 计算机科学" />
        </el-form-item>
        <el-form-item label="可见性">
          <el-radio-group v-model="form.visibility">
            <el-radio-button value="private">私有</el-radio-button>
            <el-radio-button value="team">团队</el-radio-button>
            <el-radio-button value="public">公开</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">创建并进入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.filter-bar {
  display: flex;
  gap: 8px;
  align-items: center;
}
</style>
