<script setup lang="ts">
import { computed, reactive, ref, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useCourseStore } from '@/stores/course'
import type { CourseUpdate } from '@/types/api'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => Number(route.params.courseId))
const courseStore = useCourseStore()

interface FormShape {
  course_code: string
  course_name: string
  subject: string
  visibility: string
  description: string
}

const form = reactive<FormShape>({
  course_code: '',
  course_name: '',
  subject: '',
  visibility: 'private',
  description: '',
})

const submitting = ref(false)

watchEffect(() => {
  const c = courseStore.current
  if (c) {
    form.course_code = c.course_code
    form.course_name = c.course_name
    form.subject = c.subject || ''
    form.visibility = c.visibility
    form.description = c.description || ''
  }
})

const original = computed(() => courseStore.current)
const dirty = computed(() => {
  if (!original.value) return false
  return (
    form.course_code !== original.value.course_code ||
    form.course_name !== original.value.course_name ||
    form.subject !== (original.value.subject || '') ||
    form.visibility !== original.value.visibility ||
    form.description !== (original.value.description || '')
  )
})

async function save() {
  submitting.value = true
  try {
    const payload: CourseUpdate = {
      course_code: form.course_code,
      course_name: form.course_name,
      subject: form.subject || undefined,
      visibility: form.visibility,
      description: form.description || undefined,
    }
    await courseStore.updateCourse(courseId.value, payload)
    ElMessage.success('已保存')
  } finally {
    submitting.value = false
  }
}

async function removeCourse() {
  await courseStore.removeCourse(courseId.value)
  ElMessage.success('已删除')
  router.replace('/courses')
}
</script>

<template>
  <div class="settings-page">
    <section class="section">
      <div class="section__title">课程信息</div>
      <el-form label-width="120px">
        <el-form-item label="课程代码">
          <el-input v-model="form.course_code" />
        </el-form-item>
        <el-form-item label="课程名称">
          <el-input v-model="form.course_name" />
        </el-form-item>
        <el-form-item label="学科">
          <el-input v-model="form.subject" placeholder="选填" />
        </el-form-item>
        <el-form-item label="可见性">
          <el-radio-group v-model="form.visibility">
            <el-radio-button value="private">私有</el-radio-button>
            <el-radio-button value="team">团队</el-radio-button>
            <el-radio-button value="public">公开</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="4" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :disabled="!dirty" :loading="submitting" @click="save">
            保存
          </el-button>
        </el-form-item>
      </el-form>
    </section>

    <section class="section">
      <div class="section__title">危险操作</div>
      <el-alert
        type="warning"
        :closable="false"
        title="删除课程将级联删除其文档、知识点和关系，且不可恢复。"
      />
      <div style="margin-top: 12px">
        <el-popconfirm title="确认删除该课程？" @confirm="removeCourse">
          <template #reference>
            <el-button type="danger">删除课程</el-button>
          </template>
        </el-popconfirm>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;

</style>
