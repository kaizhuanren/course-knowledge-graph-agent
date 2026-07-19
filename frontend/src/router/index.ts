import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/Login.vue'),
    meta: { layout: 'blank', title: '登录' },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/Register.vue'),
    meta: { layout: 'blank', title: '注册' },
  },
  {
    path: '/',
    redirect: '/dashboard',
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/Dashboard.vue'),
    meta: { title: '工作台', icon: 'DataLine' },
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('@/views/Chat.vue'),
    meta: { title: '智能对话', icon: 'Share' },
  },
  {
    path: '/agent-intro',
    name: 'agent-intro',
    component: () => import('@/views/AgentIntro.vue'),
    meta: { title: '智能体介绍', icon: 'Histogram' },
  },
  {
    path: '/courses',
    name: 'courses',
    component: () => import('@/views/Courses.vue'),
    meta: { title: '课程', icon: 'Reading' },
  },
  {
    path: '/llm-configs',
    name: 'llm-configs',
    component: () => import('@/views/LlmConfigs.vue'),
    meta: { title: '模型配置', icon: 'Cpu', role: 'admin' },
  },
  {
    path: '/agent-configs',
    name: 'agent-configs',
    component: () => import('@/views/AgentConfigs.vue'),
    meta: { title: 'Agent 配置', icon: 'Setting', role: 'admin' },
  },
  {
    path: '/logs',
    name: 'logs',
    component: () => import('@/views/Logs.vue'),
    meta: { title: '日志', icon: 'Document', role: 'admin' },
  },
  {
    path: '/users',
    name: 'users',
    component: () => import('@/views/Users.vue'),
    meta: { title: '用户', icon: 'User', role: 'admin' },
  },
  {
    path: '/courses/:courseId',
    component: () => import('@/views/course/CourseLayout.vue'),
    props: true,
    children: [
      {
        path: '',
        name: 'course-overview',
        component: () => import('@/views/course/Overview.vue'),
        meta: { title: '概览' },
      },
      {
        path: 'documents',
        name: 'course-documents',
        component: () => import('@/views/course/Documents.vue'),
        meta: { title: '文档' },
      },
      {
        path: 'build',
        name: 'course-build',
        component: () => import('@/views/course/Build.vue'),
        meta: { title: '构建' },
      },
      {
        path: 'chapters',
        name: 'course-chapters',
        component: () => import('@/views/course/Chapters.vue'),
        meta: { title: '章节' },
      },
      {
        path: 'knowledge-points',
        name: 'course-knowledge-points',
        component: () => import('@/views/course/KnowledgePoints.vue'),
        meta: { title: '知识点' },
      },
      {
        path: 'relations',
        name: 'course-relations',
        component: () => import('@/views/course/Relations.vue'),
        meta: { title: '关系' },
      },
      {
        path: 'graph',
        name: 'course-graph',
        component: () => import('@/views/course/Graph.vue'),
        meta: { title: '图谱' },
      },
      {
        path: 'quality',
        name: 'course-quality',
        component: () => import('@/views/course/Quality.vue'),
        meta: { title: '质量报告' },
      },
      {
        path: 'exports',
        name: 'course-exports',
        component: () => import('@/views/course/Exports.vue'),
        meta: { title: '导出' },
      },
      {
        path: 'settings',
        name: 'course-settings',
        component: () => import('@/views/course/Settings.vue'),
        meta: { title: '设置' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/Error404.vue'),
    meta: { layout: 'blank', title: '页面未找到' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 }
  },
})

router.beforeEach((to, _from, next) => {
  const auth = useAuthStore()
  if (to.meta.layout !== 'blank' && !auth.isLoggedIn) {
    return next({ name: 'login', query: { redirect: to.fullPath } })
  }
  if (to.meta.role === 'admin' && !auth.isAdmin) {
    return next({ name: 'dashboard' })
  }
  next()
})

router.afterEach((to) => {
  const title = to.meta.title as string | undefined
  document.title = title ? `${title} · 课程知识图谱构建智能体` : '课程知识图谱构建智能体'
})

export default router
