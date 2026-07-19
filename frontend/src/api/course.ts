import { http } from './request'
import type { CourseCreate, CourseOut, CourseSummary, CourseUpdate } from '@/types/api'

export function listCourses() {
  return http.get<CourseOut[]>('/courses')
}

export function createCourse(payload: CourseCreate) {
  return http.post<CourseOut>('/courses', payload)
}

export function getCourse(courseId: number) {
  return http.get<CourseOut>(`/courses/${courseId}`)
}

export function updateCourse(courseId: number, payload: CourseUpdate) {
  return http.put<CourseOut>(`/courses/${courseId}`, payload)
}

export function deleteCourse(courseId: number) {
  return http.delete<{ message: string }>(`/courses/${courseId}`)
}

export function courseSummary(courseId: number) {
  return http.get<CourseSummary>(`/courses/${courseId}/summary`)
}
