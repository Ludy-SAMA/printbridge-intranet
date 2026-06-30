<template>
  <main class="panel">
    <header class="bar">
      <span>打印预览</span>
      <span class="spacer"></span>
      <span class="fn">{{ fileName }}</span>
      <span class="spacer"></span>
      <a :href="previewUrl" target="_blank" class="open-btn">在新窗口打开</a>
    </header>
    <div class="content">
      <iframe :src="previewUrl" class="frame"></iframe>
    </div>
  </main>
</template>

<script setup lang="ts">
defineProps<{
  previewUrl: string
  fileName?: string
  pageCount: number
  loading: boolean
}>()
</script>

<style scoped>
.panel {
  flex: 1; display: flex; flex-direction: column;
  background: #e5e7eb;
  /* debug: red border to verify rendering */
  border: 3px solid red;
}

.bar {
  display: flex; align-items: center; gap: 10px; flex-shrink: 0;
  padding: 8px 16px; background: #fff;
  border-bottom: 1px solid #e2e8f0;
  color: #1e293b; font-size: 12px;
}
.bar .spacer { flex: 1; }
.bar .fn { color: #64748b; max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.open-btn { color: #2563eb; font-size: 12px; }

.content { flex: 1; position: relative; }
.frame {
  position: absolute; top: 0; left: 0; width: 100%; height: 100%;
  border: none; background: #fff;
}
</style>
