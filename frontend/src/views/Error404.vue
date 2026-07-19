<script setup lang="ts">
import { useRouter } from 'vue-router'
const router = useRouter()
</script>

<template>
  <div class="error-page">
    <div class="error-page__panel">
      <div class="error-page__code">404</div>
      <div class="error-page__title">页面不存在或已被移除</div>
      <div class="error-page__help">请检查 URL 是否正确，或返回工作台继续操作</div>
      <el-button type="primary" @click="router.replace('/dashboard')">回到工作台</el-button>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.error-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #18233f 0%, #0e1428 100%);
  color: #fff;

  &__panel {
    background: $color-bg-surface;
    color: $color-text-primary;
    padding: 48px 64px;
    border-radius: $radius-lg;
    text-align: center;
    box-shadow: $shadow-lg;
  }
  &__code {
    font-size: 64px;
    font-weight: 700;
    color: $color-primary;
  }
  &__title {
    font-size: 18px;
    margin: 12px 0 4px;
  }
  &__help {
    color: $color-text-secondary;
    margin-bottom: 20px;
  }
}
</style>
