<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Lock, User, Right, Connection, Document, View } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const formRef = ref<FormInstance>()
const form = reactive({ username: '', password: '' })
const submitting = ref(false)

const rules: FormRules = {
  username: [{ required: true, message: '请输入用户名或邮箱', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

const features = [
  { icon: Connection, title: '结构化识别', desc: '自动识别章节、抽取候选知识点' },
  { icon: Document, title: '证据可追溯', desc: '每个知识点与原文位置一一对应' },
  { icon: View, title: '可视化治理', desc: '关系方向反转、批量通过高置信度结果' },
]

async function submit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    await auth.login(form)
    ElMessage.success(`欢迎回来，${auth.user?.full_name || auth.user?.username}`)
    const redirect = (route.query.redirect as string) || '/dashboard'
    router.replace(redirect)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <section class="login-page__panel">
      <div class="login-page__brand">
        <div class="login-page__logo" aria-hidden="true">
          <span>KG</span>
        </div>
        <div>
          <div class="login-page__title">课程知识图谱构建智能体</div>
          <div class="login-page__subtitle">将课程资料转化为可审核、可追溯的知识网络</div>
        </div>
      </div>

      <div class="login-page__features">
        <div v-for="f in features" :key="f.title" class="feature">
          <span class="feature__icon">
            <el-icon><component :is="f.icon" /></el-icon>
          </span>
          <div class="feature__text">
            <div class="feature__title">{{ f.title }}</div>
            <div class="feature__desc">{{ f.desc }}</div>
          </div>
        </div>
      </div>

      <div class="login-page__stats">
        <div>
          <div class="stat__value">1,260+</div>
          <div class="stat__label">候选知识点</div>
        </div>
        <div>
          <div class="stat__value">186</div>
          <div class="stat__label">关系条目</div>
        </div>
        <div>
          <div class="stat__value">82</div>
          <div class="stat__label">质量评分</div>
        </div>
      </div>
    </section>

    <section class="login-page__form-wrap">
      <div class="login-page__form">
        <div class="login-page__form-head">
          <h2 class="login-page__form-title">欢迎回来</h2>
          <p class="login-page__form-help">使用教师或管理员账号登录工作台</p>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          class="login-page__form-body"
          @submit.prevent="submit"
        >
          <el-form-item label="用户名 / 邮箱" prop="username">
            <el-input
              v-model="form.username"
              :prefix-icon="User"
              placeholder="teacher / admin"
              size="large"
            />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              :prefix-icon="Lock"
              placeholder="请输入密码"
              size="large"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-button
            type="primary"
            class="login-page__submit"
            :loading="submitting"
            size="large"
            @click="submit"
          >
            登录 <el-icon class="el-icon--right"><Right /></el-icon>
          </el-button>
        </el-form>

        <div class="login-page__footer">
          <router-link to="/register">注册新账号</router-link>
          <span class="dot">·</span>
          <span class="muted">忘记密码请联系管理员</span>
        </div>
      </div>

      <div class="login-page__legal">© 2025 课程知识图谱构建智能体 · 教师可控 · 证据可追溯 · 图谱可治理</div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.login-page {
  display: grid;
  grid-template-columns: 1.05fr 1fr;
  min-height: 100vh;
  background: linear-gradient(135deg, #1a2238 0%, #0f1525 100%);
  color: #fff;

  &__panel {
    position: relative;
    padding: 56px 72px;
    display: flex;
    flex-direction: column;
    gap: 48px;
    background:
      radial-gradient(80% 60% at 20% 20%, rgba(45, 108, 223, 0.3), transparent 60%),
      radial-gradient(60% 50% at 80% 80%, rgba(124, 58, 237, 0.15), transparent 60%),
      linear-gradient(160deg, #1a2238 0%, #0f1525 100%);
  }

  &__brand {
    display: flex;
    gap: 14px;
    align-items: center;
  }

  &__logo {
    width: 44px;
    height: 44px;
    border-radius: 10px;
    background: linear-gradient(135deg, $color-blue-500 0%, $color-blue-600 100%);
    color: #fff;
    font-weight: 700;
    font-size: 16px;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 8px 24px rgba(45, 108, 223, 0.35);
  }

  &__title {
    font-size: 22px;
    font-weight: 600;
    letter-spacing: 0.01em;
  }

  &__subtitle {
    margin-top: 4px;
    color: rgba(255, 255, 255, 0.6);
    font-size: 13px;
  }

  &__features {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  &__stats {
    display: flex;
    gap: 32px;
    margin-top: auto;
    padding-top: 32px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }

  &__form-wrap {
    background: $color-bg-surface;
    color: $color-text-primary;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    padding: 32px;
  }

  &__form {
    width: 100%;
    max-width: 380px;
  }

  &__form-head {
    margin-bottom: 28px;
  }

  &__form-title {
    font-size: 26px;
    font-weight: 600;
    margin: 0 0 6px;
    letter-spacing: -0.01em;
    color: $color-text-strong;
  }

  &__form-help {
    margin: 0;
    color: $color-text-secondary;
    font-size: 13px;
  }

  &__form-body {
    :deep(.el-form-item) {
      margin-bottom: 18px;
    }
    :deep(.el-form-item__label) {
      font-weight: 500;
      color: $color-text-regular;
      padding-bottom: 4px;
    }
  }

  &__submit {
    width: 100%;
    height: 42px;
    font-size: 14px;
    font-weight: 500;
    margin-top: 4px;
  }

  &__footer {
    margin-top: 20px;
    display: flex;
    gap: 8px;
    align-items: center;
    color: $color-text-secondary;
    font-size: 12px;

    .dot { color: $color-text-placeholder; }
  }

  &__legal {
    margin-top: 24px;
    font-size: 11px;
    color: $color-text-placeholder;
    text-align: center;
  }
}

.feature {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 14px 16px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  transition: background $motion-base $ease-standard, border-color $motion-base $ease-standard;

  &:hover {
    background: rgba(255, 255, 255, 0.06);
    border-color: rgba(255, 255, 255, 0.1);
  }

  &__icon {
    display: flex;
    width: 36px;
    height: 36px;
    align-items: center;
    justify-content: center;
    border-radius: 8px;
    background: rgba(45, 108, 223, 0.2);
    color: #aac4fb;
    font-size: 18px;
    flex-shrink: 0;
  }

  &__title {
    font-size: 14px;
    font-weight: 500;
    color: #fff;
  }

  &__desc {
    margin-top: 2px;
    font-size: 12px;
    color: rgba(255, 255, 255, 0.55);
    line-height: 1.6;
  }
}

.stat {
  &__value {
    font-size: 24px;
    font-weight: 600;
    color: #fff;
    letter-spacing: -0.01em;
  }
  &__label {
    margin-top: 4px;
    font-size: 12px;
    color: rgba(255, 255, 255, 0.5);
  }
}

@media (max-width: 960px) {
  .login-page {
    grid-template-columns: 1fr;
    &__panel {
      padding: 32px 24px;
    }
  }
}
</style>
