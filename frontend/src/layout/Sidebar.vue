<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Reading,
  Cpu,
  Setting,
  Document,
  User,
  DataLine,
  Share,
  Histogram,
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

interface NavItem {
  path: string
  title: string
  desc: string
  icon: string
  adminOnly?: boolean
}

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const iconMap = { Reading, Cpu, Setting, Document, User, DataLine, Share, Histogram }

const navItems: NavItem[] = [
  { path: '/dashboard', title: '工作台', desc: '总览', icon: 'DataLine' },
  { path: '/agent-intro', title: '智能体介绍', desc: 'ABOUT', icon: 'Histogram' },
  { path: '/chat', title: '智能对话', desc: 'RAG', icon: 'Share' },
  { path: '/courses', title: '课程', desc: '管理', icon: 'Reading' },
  { path: '/llm-configs', title: '模型配置', desc: 'LLM', icon: 'Cpu', adminOnly: true },
  { path: '/agent-configs', title: 'Agent 配置', desc: 'Prompt', icon: 'Share', adminOnly: true },
  { path: '/logs', title: '日志', desc: '审计', icon: 'Document', adminOnly: true },
  { path: '/users', title: '用户', desc: '权限', icon: 'User', adminOnly: true },
]

const items = computed(() =>
  navItems.filter((i) => !i.adminOnly || auth.isAdmin),
)

function isActive(path: string) {
  if (path === '/courses') return route.path.startsWith('/courses')
  return route.path === path
}

function go(path: string) {
  if (route.path !== path) router.push(path)
}
</script>

<template>
  <aside class="sidebar">
    <div class="sidebar__brand">
      <div class="sidebar__logo" aria-hidden="true">
        <span class="sidebar__logo-text">KG</span>
        <span class="sidebar__logo-dot" />
      </div>
      <div class="sidebar__brand-text">
        <div class="sidebar__title">课程知识图谱</div>
        <div class="sidebar__subtitle">构建智能体 · Beta</div>
      </div>
    </div>

    <nav class="sidebar__nav" aria-label="主导航">
      <button
        v-for="item in items"
        :key="item.path"
        type="button"
        class="sidebar__item"
        :class="{ 'is-active': isActive(item.path) }"
        @click="go(item.path)"
      >
        <span class="sidebar__item-icon">
          <el-icon><component :is="iconMap[item.icon as keyof typeof iconMap]" /></el-icon>
        </span>
        <span class="sidebar__item-text">
          <span class="sidebar__item-title">{{ item.title }}</span>
          <span class="sidebar__item-desc">{{ item.desc }}</span>
        </span>
        <span class="sidebar__item-indicator" />
      </button>
    </nav>

    <div class="sidebar__footer">
      <div class="sidebar__hint-title">设计原则</div>
      <ul class="sidebar__hint-list">
        <li>教师可控</li>
        <li>证据可追溯</li>
        <li>图谱可治理</li>
      </ul>
    </div>
  </aside>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.sidebar {
  display: flex;
  flex-direction: column;
  width: $layout-sider-width;
  height: 100vh;
  background:
    radial-gradient(120% 80% at 0% 0%, rgba(45, 108, 223, 0.18), transparent 60%),
    linear-gradient(180deg, $color-sider-bg-from 0%, $color-sider-bg-to 100%);
  color: $color-sider-text;
  border-right: 1px solid rgba(255, 255, 255, 0.04);

  &__brand {
    display: flex;
    align-items: center;
    gap: 12px;
    height: $layout-header-height;
    padding: 0 18px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  }

  &__logo {
    position: relative;
    width: 32px;
    height: 32px;
    border-radius: 8px;
    background: linear-gradient(135deg, $color-blue-500 0%, $color-blue-600 100%);
    color: #fff;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 4px 12px rgba(45, 108, 223, 0.35);
  }

  &__logo-text {
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 0.5px;
  }

  &__logo-dot {
    position: absolute;
    top: -2px;
    right: -2px;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: $color-success;
    box-shadow: 0 0 0 2px $color-sider-bg-from;
  }

  &__brand-text {
    line-height: 1.2;
  }

  &__title {
    color: #fff;
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 0.02em;
  }

  &__subtitle {
    color: rgba(255, 255, 255, 0.45);
    font-size: 11px;
    margin-top: 2px;
  }

  &__nav {
    flex: 1;
    padding: 12px 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
    overflow-y: auto;
  }

  &__item {
    position: relative;
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    padding: 9px 12px;
    background: transparent;
    border: 0;
    border-radius: 8px;
    color: $color-sider-text;
    cursor: pointer;
    text-align: left;
    transition: background $motion-fast $ease-standard, color $motion-fast $ease-standard;
    overflow: hidden;

    &:hover {
      background: rgba(255, 255, 255, 0.04);
      color: #fff;
    }

    &-icon {
      display: flex;
      width: 20px;
      justify-content: center;
      font-size: 16px;
      color: rgba(255, 255, 255, 0.6);
      transition: color $motion-fast $ease-standard;
    }

    &-text {
      display: flex;
      flex-direction: column;
      line-height: 1.2;
    }

    &-title {
      font-size: 13px;
      font-weight: 500;
      color: inherit;
    }

    &-desc {
      font-size: 10px;
      color: rgba(255, 255, 255, 0.4);
      letter-spacing: 0.05em;
      text-transform: uppercase;
      margin-top: 1px;
    }

    &-indicator {
      position: absolute;
      left: -10px;
      top: 50%;
      transform: translateY(-50%);
      width: 3px;
      height: 18px;
      border-radius: 0 2px 2px 0;
      background: transparent;
      transition: background $motion-fast $ease-standard;
    }

    &.is-active {
      background: $color-sider-active-bg;
      color: $color-sider-text-active;
      box-shadow: 0 4px 12px rgba(45, 108, 223, 0.3);

      .sidebar__item-icon { color: #fff; }
      .sidebar__item-title { color: #fff; }
      .sidebar__item-desc { color: rgba(255, 255, 255, 0.7); }
      .sidebar__item-indicator { background: #fff; }
    }
  }

  &__footer {
    padding: 14px 18px 18px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
  }

  &__hint-title {
    color: rgba(255, 255, 255, 0.4);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    margin-bottom: 8px;
  }

  &__hint-list {
    list-style: none;
    margin: 0;
    padding: 0;
    color: rgba(255, 255, 255, 0.7);
    font-size: 12px;
    line-height: 1.9;
  }
}
</style>
