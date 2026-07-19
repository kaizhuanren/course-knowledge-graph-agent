import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as courseApi from '@/api/course'
import type { CourseCreate, CourseOut, CourseSummary, CourseUpdate } from '@/types/api'

export const useCourseStore = defineStore('course', () => {
  const courses = ref<CourseOut[]>([])
  const current = ref<CourseOut | null>(null)
  const summary = ref<CourseSummary | null>(null)
  const loading = ref(false)

  async function fetchCourses() {
    loading.value = true
    try {
      courses.value = await courseApi.listCourses()
    } finally {
      loading.value = false
    }
  }

  async function fetchCourse(id: number) {
    current.value = await courseApi.getCourse(id)
    return current.value
  }

  async function fetchSummary(id: number) {
    summary.value = await courseApi.courseSummary(id)
    return summary.value
  }

  async function createCourse(payload: CourseCreate) {
    const created = await courseApi.createCourse(payload)
    courses.value.unshift(created)
    return created
  }

  async function updateCourse(id: number, payload: CourseUpdate) {
    const updated = await courseApi.updateCourse(id, payload)
    if (current.value?.id === id) current.value = updated
    const idx = courses.value.findIndex((c) => c.id === id)
    if (idx > -1) courses.value[idx] = updated
    return updated
  }

  async function removeCourse(id: number) {
    await courseApi.deleteCourse(id)
    courses.value = courses.value.filter((c) => c.id !== id)
    if (current.value?.id === id) current.value = null
  }

  function findCourse(id: number) {
    return courses.value.find((c) => c.id === id) || null
  }

  return {
    courses,
    current,
    summary,
    loading,
    fetchCourses,
    fetchCourse,
    fetchSummary,
    createCourse,
    updateCourse,
    removeCourse,
    findCourse,
  }
})
