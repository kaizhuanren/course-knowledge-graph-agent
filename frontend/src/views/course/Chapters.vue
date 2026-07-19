<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useGraphStore } from '@/stores/graph'
import * as graphApi from '@/api/graph'
import type { ChapterOut } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()

onMounted(() => graphStore.fetchChapters(courseId.value))

const treeData = computed(() => {
  const list = graphStore.chapters
  const map = new Map<number, ChapterOut & { children?: ChapterOut[] }>()
  list.forEach((c) => map.set(c.id, { ...c, children: [] }))
  const roots: (ChapterOut & { children?: ChapterOut[] })[] = []
  map.forEach((node) => {
    if (node.parent_id && map.has(node.parent_id)) {
      map.get(node.parent_id)!.children!.push(node)
    } else {
      roots.push(node)
    }
  })
  return roots
})

const drawerVisible = ref(false)
const editForm = ref<Partial<ChapterOut>>({})

function startCreate() {
  editForm.value = { title: '', level: 1, order_index: 0, status: 'pending' }
  drawerVisible.value = true
}

function startEdit(node: ChapterOut) {
  editForm.value = { ...node }
  drawerVisible.value = true
}

async function save() {
  if (!editForm.value.title) {
    ElMessage.warning('请输入章节标题')
    return
  }
  const versionId = graphStore.activeVersionId ?? 0
  if (editForm.value.id) {
    await graphApi.updateChapter(editForm.value.id, editForm.value)
  } else {
    await graphApi.createChapter(courseId.value, {
      version_id: versionId,
      title: editForm.value.title,
      level: editForm.value.level ?? 1,
      parent_id: editForm.value.parent_id ?? null,
      order_index: editForm.value.order_index ?? 0,
    })
  }
  ElMessage.success('已保存')
  drawerVisible.value = false
  await graphStore.fetchChapters(courseId.value)
}

async function approve(node: ChapterOut) {
  await graphApi.approveChapter(node.id)
  await graphStore.fetchChapters(courseId.value)
}

async function reject(node: ChapterOut) {
  await graphApi.rejectChapter(node.id)
  await graphStore.fetchChapters(courseId.value)
}

async function remove(node: ChapterOut) {
  await graphApi.deleteChapter(node.id)
  await graphStore.fetchChapters(courseId.value)
}
</script>

<template>
  <div class="chapters-page">
    <section class="section">
      <div class="section__title">
        章节结构
        <div class="flex-gap">
          <el-button :icon="Refresh" @click="graphStore.fetchChapters(courseId)">刷新</el-button>
          <el-button type="primary" :icon="Plus" @click="startCreate">新建章节</el-button>
        </div>
      </div>
      <el-tree
        v-if="treeData.length"
        :data="treeData"
        node-key="id"
        :props="{ label: 'title', children: 'children' }"
        default-expand-all
        class="chapter-tree"
      >
        <template #default="{ node, data }">
          <div class="chapter-tree__row">
            <div class="chapter-tree__title">
              <span>{{ data.title }}</span>
              <span class="muted">{{ data.chapter_code }} · L{{ data.level }}</span>
            </div>
            <div class="chapter-tree__actions">
              <StatusTag :status="data.status" />
              <el-button link type="primary" size="small" @click="startEdit(data)">编辑</el-button>
              <el-button link type="success" size="small" @click="approve(data)">通过</el-button>
              <el-button link type="danger" size="small" @click="reject(data)">驳回</el-button>
              <el-popconfirm title="删除该章节？" @confirm="remove(data)">
                <template #reference>
                  <el-button link type="danger" size="small">删除</el-button>
                </template>
              </el-popconfirm>
            </div>
          </div>
        </template>
      </el-tree>
      <el-empty v-else description="暂无章节，请先生成或手动创建" />
    </section>

    <el-drawer v-model="drawerVisible" :title="editForm.id ? '编辑章节' : '新建章节'" size="420px">
      <el-form label-width="92px">
        <el-form-item label="标题">
          <el-input v-model="editForm.title" />
        </el-form-item>
        <el-form-item label="层级">
          <el-input-number v-model="editForm.level" :min="1" :max="6" />
        </el-form-item>
        <el-form-item label="父章节">
          <el-select v-model="editForm.parent_id" clearable placeholder="无（顶级章节）" style="width: 100%">
            <el-option
              v-for="c in graphStore.chapters"
              :key="c.id"
              :value="c.id"
              :label="c.title"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="editForm.order_index" :min="0" :step="1" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.chapter-tree {
  &__row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    width: 100%;
  }

  &__title {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 500;
  }

  &__actions {
    display: flex;
    align-items: center;
    gap: 6px;
  }
}
</style>
