<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const formRef = ref<FormInstance>()
const form = reactive({
  username: '',
  password: '',
  full_name: '',
  email: '',
})

const rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 64, message: '长度应在 3 到 64 之间', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '至少 6 位', trigger: 'blur' },
  ],
  email: [{ type: 'email', message: '邮箱格式不正确', trigger: 'blur' }],
}

const submitting = ref(false)

async function submit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    await auth.register(form)
    ElMessage.success('注册成功，已自动登录')
    router.replace('/dashboard')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="register-page">
    <div class="register-page__card">
      <h2 class="register-page__title">注册账号</h2>
      <p class="register-page__subtitle">注册后可作为教师账号创建课程、上传资料并构建知识图谱</p>

      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="用户名" prop="username">
          <el-input v-model="form.username" placeholder="3-64 位字符" />
        </el-form-item>
        <el-form-item label="姓名">
          <el-input v-model="form.full_name" placeholder="选填，便于团队识别" />
        </el-form-item>
        <el-form-item label="邮箱" prop="email">
          <el-input v-model="form.email" placeholder="example@school.edu" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="form.password" type="password" show-password placeholder="至少 6 位" />
        </el-form-item>
        <el-button type="primary" class="register-page__submit" :loading="submitting" @click="submit">
          创建账号
        </el-button>
      </el-form>

      <div class="register-page__footer">
        已有账号？<router-link to="/login">直接登录</router-link>
      </div>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.register-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #18233f 0%, #0e1428 100%);
  padding: 32px 16px;

  &__card {
    width: 100%;
    max-width: 460px;
    background: $color-bg-surface;
    border-radius: $radius-lg;
    padding: 32px 36px;
    box-shadow: $shadow-lg;
  }

  &__title {
    margin: 0 0 4px;
    font-size: 22px;
  }

  &__subtitle {
    margin: 0 0 20px;
    color: $color-text-secondary;
    font-size: 13px;
  }

  &__submit {
    width: 100%;
    height: 40px;
  }

  &__footer {
    margin-top: 14px;
    text-align: center;
    color: $color-text-secondary;
  }
}
</style>
