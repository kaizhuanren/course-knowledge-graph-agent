<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown, SwitchButton, User as UserIcon, Bell, Search } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { ElMessageBox } from 'element-plus'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const breadcrumb = computed(() => {
  const items: { title: string; path?: string }[] = []
  if (route.matched[0]?.name !== 'login') {
    items.push({ title: '工作台', path: '/dashboard' })
  }
  const current = route.matched[route.matched.length - 1]
  if (current && current.meta?.title && current.meta.title !== items[items.length - 1]?.title) {
    items.push({ title: current.meta.title as string })
  }
  return items
})

async function handleCommand(cmd: string) {
  if (cmd === 'logout') {
    await ElMessageBox.confirm('确认退出登录？', '提示', { type: 'warning', confirmButtonText: '退出' })
    auth.logout()
    router.replace('/login')
  }
  if (cmd === 'profile') router.push('/dashboard')
}

function go(item: { title: string; path?: string }) {
  if (item.path && item.path !== route.path) router.push(item.path)
}

const roleLabel = computed(() => {
  if (auth.role === 'admin') return '管理员'
  if (auth.role === 'teacher') return '教师'
  return auth.role
})

const notificationVisible = ref(false)
const notificationCount = ref(0)
const notifications = ref<{ id: number; title: string; time: string }[]>([])

function openNotifications() {
  notificationVisible.value = !notificationVisible.value
}
</script>

<template>
  <header class="topbar">
    <nav class="topbar__breadcrumb" aria-label="面包屑">
      <el-breadcrumb separator="›">
        <el-breadcrumb-item
          v-for="(item, idx) in breadcrumb"
          :key="idx"
          :class="{ 'is-link': !!item.path }"
          @click="go(item)"
        >
          {{ item.title }}
        </el-breadcrumb-item>
      </el-breadcrumb>
    </nav>

    <div class="topbar__search">
      <el-input placeholder="搜索课程 / 知识点 / 文档" :prefix-icon="Search" size="default" clearable />
    </div>

    <div class="topbar__actions">
      <el-popover
        v-model:visible="notificationVisible"
        placement="bottom-end"
        :width="320"
        trigger="manual"
        popper-class="topbar__notif-popover"
      >
        <template #reference>
          <el-tooltip content="任务通知" placement="bottom">
            <el-badge :value="notificationCount" :max="99" :hidden="notificationCount === 0" class="topbar__bell">
              <el-button :icon="Bell" circle plain @click="openNotifications" />
            </el-badge>
          </el-tooltip>
        </template>
        <div class="topbar__notif">
          <div class="topbar__notif-title">任务通知</div>
          <div v-if="notifications.length === 0" class="topbar__notif-empty">
            <el-empty description="暂无任务" :image-size="80" />
          </div>
          <ul v-else class="topbar__notif-list">
            <li v-for="n in notifications" :key="n.id" class="topbar__notif-item">
              <div class="topbar__notif-item-title">{{ n.title }}</div>
              <div class="topbar__notif-item-time">{{ n.time }}</div>
            </li>
          </ul>
        </div>
      </el-popover>
      <el-dropdown trigger="click" @command="handleCommand">
        <button class="topbar__user" type="button">
          <span class="topbar__avatar">
            <el-icon><UserIcon /></el-icon>
          </span>
          <span class="topbar__user-text">
            <span class="topbar__username">{{ auth.user?.full_name || auth.user?.username }}</span>
            <span class="topbar__role">{{ roleLabel }}</span>
          </span>
          <el-icon class="topbar__caret"><ArrowDown /></el-icon>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="profile">个人中心</el-dropdown-item>
            <el-dropdown-item divided command="logout">
              <el-icon><SwitchButton /></el-icon> 退出登录
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </header>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.topbar {
  display: flex;
  align-items: center;
  height: $layout-header-height;
  padding: 0 24px;
  background: $color-bg-surface;
  border-bottom: 1px solid $color-border-light;
  gap: 16px;

  &__breadcrumb {
    min-width: 200px;
    :deep(.is-link) {
      cursor: pointer;
      color: $color-text-secondary;
      &:hover { color: $color-primary; }
    }
    :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) {
      color: $color-text-strong;
      font-weight: 600;
    }
  }

  &__search {
    flex: 1;
    max-width: 360px;

    :deep(.el-input__wrapper) {
      background: $color-neutral-50;
      box-shadow: 0 0 0 1px transparent inset;
      transition: background $motion-base $ease-standard, box-shadow $motion-base $ease-standard;

      &:hover {
        background: $color-neutral-0;
        box-shadow: 0 0 0 1px $color-border inset;
      }
      &.is-focus {
        background: $color-neutral-0;
        box-shadow: 0 0 0 1px $color-primary inset;
      }
    }
  }

  &__actions {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-left: auto;
  }

  &__bell {
    :deep(.el-badge__content) {
      top: 4px;
      right: 4px;
    }
  }

  &__user {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 10px 4px 4px;
    background: transparent;
    border: 1px solid transparent;
    border-radius: $radius-pill;
    cursor: pointer;
    color: $color-text-regular;
    transition: background $motion-fast $ease-standard, border-color $motion-fast $ease-standard;

    &:hover {
      background: $color-bg-soft;
      border-color: $color-border-light;
    }
  }

  &__avatar {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: linear-gradient(135deg, $color-blue-400 0%, $color-blue-600 100%);
    color: #fff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
  }

  &__user-text {
    display: flex;
    flex-direction: column;
    line-height: 1.2;
  }

  &__username {
    font-size: 13px;
    font-weight: 500;
    color: $color-text-strong;
  }

  &__role {
    font-size: 10px;
    color: $color-text-secondary;
    margin-top: 1px;
  }

  &__caret {
    color: $color-text-secondary;
    font-size: 12px;
  }
}

.topbar__notif {
  &-title {
    font-size: 14px;
    font-weight: 600;
    color: $color-text-strong;
    padding: 4px 0 12px;
    border-bottom: 1px solid $color-border-light;
    margin-bottom: 8px;
  }

  &-empty {
    padding: 12px 0;
  }

  &-list {
    list-style: none;
    margin: 0;
    padding: 0;
    max-height: 320px;
    overflow-y: auto;
  }

  &-item {
    padding: 10px 4px;
    border-radius: 6px;
    cursor: pointer;
    transition: background $motion-fast $ease-standard;

    &:hover {
      background: $color-bg-soft;
    }

    &-title {
      font-size: 13px;
      color: $color-text-regular;
      margin-bottom: 4px;
    }

    &-time {
      font-size: 11px;
      color: $color-text-secondary;
    }
  }
}
</style>
