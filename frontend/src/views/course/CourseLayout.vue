<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CourseHeader from '@/components/CourseHeader.vue'
import { useCourseStore } from '@/stores/course'
import { useGraphStore } from '@/stores/graph'
import * as graphApi from '@/api/graph'
import { ElMessage, ElMessageBox } from 'element-plus'

const route = useRoute()
const router = useRouter()
const courseStore = useCourseStore()
const graphStore = useGraphStore()

const courseId = computed(() => Number(route.params.courseId))
const ready = ref(false)

async function loadAll() {
  if (!courseId.value) return
  ready.value = false
  try {
    const [course] = await Promise.all([
      courseStore.fetchCourse(courseId.value),
      courseStore.fetchSummary(courseId.value),
      graphStore.fetchVersions(courseId.value),
    ])
    const requestedVersion = Number(route.query.version || 0)
    const selected = graphStore.versions.find((item) => item.id === requestedVersion)
      ?? graphStore.versions.find((item) => item.id === course?.active_version_id)
      ?? graphStore.versions.find((item) => ['waiting_review', 'draft'].includes(item.status))
      ?? graphStore.versions.find((item) => item.status !== 'superseded')
      ?? graphStore.versions[0]
    graphStore.setActiveVersion(selected?.id ?? course?.active_version_id ?? null)
  } finally {
    ready.value = true
  }
}

onMounted(loadAll)
watch(courseId, loadAll)

function onAction(key: string) {
  if (key === 'documents') router.push(`/courses/${courseId.value}/documents`)
  if (key === 'build') router.push(`/courses/${courseId.value}/build`)
}

async function changeVersion(id: number) {
  graphStore.setActiveVersion(id)
  await router.replace({ query: { ...route.query, version: String(id) } })
}

async function publishVersion(id: number) {
  await ElMessageBox.confirm('发布后将替换当前公开版本，是否继续？', '发布图谱', { type: 'warning' })
  await graphApi.publishGraph(courseId.value, id)
  await Promise.all([
    courseStore.fetchCourse(courseId.value),
    courseStore.fetchSummary(courseId.value),
    graphStore.fetchVersions(courseId.value),
  ])
  graphStore.setActiveVersion(id)
  ElMessage.success('图谱版本已发布')
}

async function approveVersion(id: number) {
  await ElMessageBox.confirm(
    '将通过当前版本全部待审核的章节、知识点和关系。请确认已经完成抽查。',
    '审核通过',
    { type: 'warning', confirmButtonText: '确认通过' },
  )
  const result = await graphApi.approveGraphVersion(courseId.value, id)
  await Promise.all([
    courseStore.fetchCourse(courseId.value),
    courseStore.fetchSummary(courseId.value),
    graphStore.fetchVersions(courseId.value),
  ])
  graphStore.setActiveVersion(id)
  ElMessage.success(
    result.approved_total
      ? `审核完成，共通过 ${result.approved_total} 项`
      : '当前版本没有剩余待审核项',
  )
}

async function activateVersion(id: number) {
  await ElMessageBox.confirm('将此历史版本重新设为当前发布版本？', '版本回滚', { type: 'warning' })
  await graphApi.activateVersion(courseId.value, id)
  await Promise.all([courseStore.fetchCourse(courseId.value), graphStore.fetchVersions(courseId.value)])
  graphStore.setActiveVersion(id)
  ElMessage.success('已切换到历史版本')
}
</script>

<template>
  <div v-if="courseStore.current" class="course-layout">
    <CourseHeader
      :course="courseStore.current"
      :pending-count="courseStore.summary?.pending_review_count"
      :versions="graphStore.versions"
      :selected-version-id="graphStore.activeVersionId"
      @action="onAction"
      @version-change="changeVersion"
      @approve="approveVersion"
      @publish="publishVersion"
      @activate="activateVersion"
    />
    <div class="course-layout__content">
      <router-view v-if="ready" :key="`${String(route.name)}-${graphStore.activeVersionId}`" />
      <div v-else v-loading="true" class="course-layout__loading" />
    </div>
  </div>
  <el-empty v-else description="课程不存在或正在加载" />
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.course-layout {
  display: flex;
  flex-direction: column;
  min-height: 100%;

  &__content {
    padding: 16px 20px 24px;
    flex: 1;
  }

  &__loading {
    height: 320px;
    display: flex;
    align-items: center;
    justify-content: center;
  }
}
</style>
