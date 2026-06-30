<template>
  <div class="uploader">
    <div
      class="zone"
      :class="{ 'drag-over': dragging, 'has-file': file }"
      @click="fileInput?.click()"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <div class="icon">{{ file ? '📄' : '📁' }}</div>
      <div class="label">{{ file ? '点击更换文件' : '请上传需要打印的文件' }}</div>
      <div class="hint">点击选择或拖拽文件到此处</div>
      <input ref="fileInput" type="file" accept=".pdf,.docx,.xlsx,.xls,.csv,.jpg,.jpeg,.png" @change="onSelect" hidden>
    </div>

    <div v-if="file" class="file-info">
      <span>{{ iconByExt(file.name) }}</span>
      <div class="fi-detail">
        <div class="fi-name">{{ file.name }}</div>
        <div class="fi-size">{{ fmtSize(file.size) }}</div>
      </div>
      <button class="fi-del" @click="clear" :disabled="uploading">✕</button>
    </div>

    <div class="hint-text">支持 PDF、DOCX、XLSX、CSV、JPG、PNG | 不超过 50MB</div>

    <div v-if="uploading" class="progress-wrap">
      <div class="bar"><div class="fill" :style="{ width: progress + '%' }"></div></div>
      <div class="text">{{ statusText }}</div>
    </div>

    <button class="btn" :disabled="!file || uploading" @click="startUpload">
      {{ uploading ? '上传中...' : '开始上传' }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'

const emit = defineEmits<{ upload: [file: File] }>()
const fileInput = ref<HTMLInputElement | null>(null)

const ALLOWED = ['.pdf','.docx','.xlsx','.xls','.csv','.jpg','.jpeg','.png']
const MAX_SIZE = 50 * 1024 * 1024

const file = ref<File | null>(null)
const dragging = ref(false)
const uploading = ref(false)
const progress = ref(0)
const statusText = ref('')

function onSelect(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (f) setFile(f)
}
function onDrop(e: DragEvent) {
  dragging.value = false
  const f = e.dataTransfer?.files?.[0]
  if (f) setFile(f)
}

function setFile(f: File) {
  const ext = '.' + f.name.split('.').pop()!.toLowerCase()
  if (!ALLOWED.includes(ext)) { alert('仅支持 PDF、DOCX、XLSX、XLS、CSV、JPG、PNG'); return }
  if (f.size > MAX_SIZE) { alert('文件超过 50MB'); return }
  file.value = f
}

function clear() {
  if (uploading.value) return
  file.value = null
  progress.value = 0
  statusText.value = ''
}

async function startUpload() {
  if (!file.value || uploading.value) return
  uploading.value = true
  statusText.value = '正在上传...'
  progress.value = 0

  // Simulate progress (real progress via XHR would be better but this is fine for V1)
  const interval = setInterval(() => {
    if (progress.value < 90) progress.value += 10
  }, 200)

  try {
    emit('upload', file.value)
    progress.value = 100
    statusText.value = '正在生成预览...'
  } catch {
    uploading.value = false
    statusText.value = ''
  } finally {
    clearInterval(interval)
  }
}

function iconByExt(name: string) {
  const m: Record<string,string> = { pdf:'📕', docx:'📘', jpg:'🖼️', jpeg:'🖼️', png:'🖼️' }
  return m[name.split('.').pop()?.toLowerCase() || ''] || '📎'
}
function fmtSize(b: number) {
  if (b < 1024) return b + ' B'
  if (b < 1048576) return (b / 1024).toFixed(1) + ' KB'
  return (b / 1048576).toFixed(1) + ' MB'
}
</script>

<style scoped>
.uploader { width: 100%; max-width: 480px; }
.zone {
  background: #fff; border: 2px dashed #e2e8f0; border-radius: 8px;
  padding: 48px 24px; text-align: center; cursor: pointer;
  transition: .2s;
}
.zone:hover { border-color: #2563eb; background: #eff6ff; }
.zone.drag-over { border-color: #2563eb; background: #dbeafe; }
.zone.has-file { border-style: solid; border-color: #16a34a; background: #f0fdf4; }
.zone .icon { font-size: 48px; margin-bottom: 12px; }
.zone .label { font-size: 16px; font-weight: 600; }
.zone .hint { font-size: 13px; color: #64748b; margin-top: 4px; }
.file-info {
  background: #fff; border: 1px solid #e2e8f0; border-radius: 8px;
  padding: 14px; margin-top: 12px; display: flex; align-items: center; gap: 12px;
}
.fi-detail { flex:1; min-width:0; }
.fi-name { font-weight: 600; font-size: 14px; word-break: break-all; }
.fi-size { font-size: 12px; color: #64748b; }
.fi-del { background: none; border: none; color: #dc2626; font-size: 18px; cursor: pointer; }
.hint-text { text-align: center; font-size: 12px; color: #64748b; margin: 12px 0; }
.btn {
  display: block; width: 100%; padding: 12px; border: none; border-radius: 8px;
  background: #2563eb; color: #fff; font-size: 16px; font-weight: 600; cursor: pointer;
}
.btn:disabled { opacity: .5; cursor: not-allowed; }
.progress-wrap { margin-top: 12px; }
.bar { height: 6px; background: #e2e8f0; border-radius: 3px; overflow: hidden; }
.fill { height: 100%; background: #2563eb; transition: width .3s; width: 0; }
.text { text-align: center; font-size: 13px; color: #64748b; margin-top: 6px; }
</style>
