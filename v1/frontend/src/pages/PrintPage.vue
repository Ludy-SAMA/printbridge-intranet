<template>
  <div class="print-layout">
    <div v-if="toast.msg" class="toast" :class="toast.type">{{ toast.msg }}</div>

    <!-- Left -->
    <PrintSettings
      :file-info="fileInfo"
      :printers="printers"
      :proxy-host="proxyHost"
      :online="online"
      :submitting="submitting"
      @submit="doPrint"
      @back="goUpload"
      @update:preview-options="onPreviewOptions"
    />

    <!-- Right -->
    <main class="preview">
      <header class="preview-bar">
        <span>打印预览</span>
        <span class="spacer"></span>
        <span class="fn">{{ fileInfo?.file_name }}</span>
        <span class="spacer"></span>
        <!-- Zoom -->
        <button @click="zoom = Math.max(25, zoom - 25)" :disabled="zoom <= 25">−</button>
        <span class="pct">{{ zoom }}%</span>
        <button @click="zoom = Math.min(200, zoom + 25)" :disabled="zoom >= 200">+</button>
        <button @click="zoom = 100">100%</button>
        <!-- Pages -->
        <template v-if="totalPages > 1">
          <span class="spacer"></span>
          <button @click="curPage = Math.max(1, curPage - 1)" :disabled="curPage <= 1">◀</button>
          <span>第 {{ curPage }} / {{ totalPages }} 页</span>
          <button @click="curPage = Math.min(totalPages, curPage + 1)" :disabled="curPage >= totalPages">▶</button>
        </template>
      </header>
      <div class="preview-content">
        <!-- A4 纸张模拟 -->
        <div class="a4-paper" :class="orientation" :style="zoomStyle">
          <iframe :src="iframeSrc" class="preview-frame"></iframe>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { buildPreviewQuery, getFileInfo, type FileInfo, type PreviewOptions } from '../api/files'
import { getPrinters, getStatus, type Printer } from '../api/printers'
import { submitPrint, type PrintParams } from '../api/print'
type PrintFormData = Omit<PrintParams, 'file_id'>
import PrintSettings from '../components/PrintSettings.vue'

const route = useRoute()
const router = useRouter()

const fileId = route.params.fileId as string
const loading = ref(true)
const submitting = ref(false)
const fileInfo = ref<FileInfo | null>(null)
const printers = ref<Printer[]>([])
const proxyHost = ref('')
const online = ref(false)
const toast = ref<{ msg: string; type: string }>({ msg: '', type: 'success' })

// Preview state
const curPage = ref(1)
const zoom = ref(100)
const previewOptions = ref<PreviewOptions>({
  orientation: 'portrait',
  scale_mode: 'fit_width',
  scale_percent: 100,
  margin_preset: 'custom',
  margin_top_mm: 10,
  margin_right_mm: 10,
  margin_bottom_mm: 10,
  margin_left_mm: 10,
})

const totalPages = computed(() => fileInfo.value?.page_count || 1)
const orientation = computed(() => previewOptions.value.orientation)
const fileUrl = computed(() => {
  const query = buildPreviewQuery(previewOptions.value)
  return `/api/files/preview/${fileId}?${query.toString()}`
})

// iframe URL — 隐藏浏览器 PDF 工具栏，用左侧面板控制所有打印参数
const iframeSrc = computed(() => {
  return `${fileUrl.value}#toolbar=0&navpanes=0&scrollbar=0&page=${curPage.value}`
})

// Zoom transform
const zoomStyle = computed(() => ({
  transform: `scale(${zoom.value / 100})`,
  transformOrigin: 'top left',
}))

async function refreshFileInfo(options = previewOptions.value) {
  try {
    fileInfo.value = await getFileInfo(fileId, options)
  } catch {
    showToast('文件信息加载失败', 'error')
  }
}

function applyPrintOrientationStyle(options: PreviewOptions) {
  let style = document.getElementById('print-orientation-style') as HTMLStyleElement | null
  if (!style) {
    style = document.createElement('style')
    style.id = 'print-orientation-style'
    document.head.appendChild(style)
  }
  const margin = `${options.margin_top_mm}mm ${options.margin_right_mm}mm ${options.margin_bottom_mm}mm ${options.margin_left_mm}mm`
  style.textContent = `@page { size: A4 ${options.orientation}; margin: ${margin}; }`
}

onMounted(async () => {
  const [infoR, printersR, statusR] = await Promise.allSettled([
    getFileInfo(fileId, previewOptions.value),
    getPrinters(),
    getStatus(),
  ])

  if (infoR.status === 'fulfilled') fileInfo.value = infoR.value
  else showToast('文件信息加载失败', 'error')

  if (printersR.status === 'fulfilled') {
    printers.value = printersR.value.printers || []
    proxyHost.value = printersR.value.proxy_host || ''
  }

  if (statusR.status === 'fulfilled') {
    online.value = statusR.value.status === 'online'
    proxyHost.value = proxyHost.value || statusR.value.proxy_host || ''
  } else {
    online.value = true
  }

  loading.value = false
  applyPrintOrientationStyle(previewOptions.value)
})

watch(previewOptions, async (value) => {
  curPage.value = 1
  applyPrintOrientationStyle(value)
  await refreshFileInfo(value)
}, { deep: true })

async function doPrint(params: PrintFormData) {
  submitting.value = true
  try {
    const result = await submitPrint({ ...params, file_id: fileId })
    showToast(result.message || '打印任务已提交', 'success')
  } catch (e: any) {
    showToast(e.message || '打印失败', 'error')
  } finally {
    submitting.value = false
  }
}

function onPreviewOptions(options: PreviewOptions) {
  previewOptions.value = { ...options }
}

function goUpload() { router.push('/upload') }

function showToast(msg: string, type: string) {
  toast.value = { msg, type }
  setTimeout(() => { toast.value = { msg: '', type: '' } }, 3000)
}
</script>

<style scoped>
.print-layout { display: flex; height: 100vh; overflow: hidden; }
.toast {
  position: fixed; top: 20px; left: 50%; transform: translateX(-50%);
  padding: 10px 28px; border-radius: 8px; font-size: 13px; font-weight: 600;
  z-index: 9999; box-shadow: 0 4px 20px rgba(0,0,0,.25);
}
.toast.success { background: #166534; color: #fff; }
.toast.error { background: #991b1b; color: #fff; }

.preview {
  flex: 1; display: flex; flex-direction: column;
  background: #525659; min-width: 0;
}
.preview-bar {
  display: flex; align-items: center; gap: 10px; flex-shrink: 0;
  padding: 8px 16px; background: #323639; color: #e8ea8d; font-size: 12px;
  user-select: none;
}
.preview-bar button {
  background: #475569; border: none; color: #e8ea8d;
  padding: 3px 8px; border-radius: 3px; cursor: pointer; font-size: 12px; font-family: inherit;
}
.preview-bar button:hover:not(:disabled) { background: #64748b; }
.preview-bar button:disabled { opacity: .35; cursor: not-allowed; }
.preview-bar .spacer { flex: 1; }
.preview-bar .fn { color: #9aa0a6; max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.preview-bar .pct { min-width: 40px; text-align: center; }
.open-btn { color: #8ab4f8; font-size: 12px; }

.preview-content {
  flex: 1; overflow: auto;
  display: flex; align-items: flex-start; justify-content: center;
  padding: 24px;
}
/* A4 纸张 */
.a4-paper {
  background: #fff;
  box-shadow: 0 2px 12px rgba(0,0,0,.3);
  transition: all .25s;
  flex-shrink: 0;
  overflow: visible;
}
/* 纵向 A4: 210 × 297 */
.a4-paper.portrait {
  width: 210mm; height: 297mm;
}
/* 横向 A4: 297 × 210 */
.a4-paper.landscape {
  width: 297mm; height: 210mm;
}
.preview-frame {
  width: 100%; height: 100%; border: none;
}

@media print {
  .toast,
  .preview-bar,
  :deep(.sidebar) {
    display: none !important;
  }

  .print-layout,
  .preview,
  .preview-content {
    display: block;
    height: auto;
    min-height: 0;
    overflow: visible;
    background: #fff;
  }

  .preview-content {
    padding: 0;
  }

  .a4-paper.portrait {
    width: 190mm;
    height: auto;
    box-shadow: none;
    transform: none !important;
    overflow: visible;
  }

  .a4-paper.landscape {
    width: 277mm;
    height: auto;
    box-shadow: none;
    transform: none !important;
    overflow: visible;
  }

  .preview-frame {
    width: 100%;
    border: none;
  }

  .a4-paper.portrait .preview-frame {
    height: 277mm;
  }

  .a4-paper.landscape .preview-frame {
    height: 190mm;
  }
}
</style>
