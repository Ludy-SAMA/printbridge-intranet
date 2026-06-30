<template>
  <aside class="sidebar">
    <div class="hd">
      <h1>PrintBridge</h1>
      <p>提交端上传，打印端代打</p>
    </div>

    <div class="body">
      <!-- File info -->
      <div class="card" v-if="fileInfo">
        <span class="c-icon">{{ extIcon(fileInfo.file_ext) }}</span>
        <div>
          <div class="c-name">{{ fileInfo.file_name }}</div>
          <div class="c-meta">{{ fmtSize(fileInfo.file_size) }} · {{ fileInfo.page_count }} 页</div>
        </div>
      </div>

      <div class="fld"><label>代理打印机</label>
        <select v-model="form.printer_name">
          <option v-for="p in printers" :key="p.name" :value="p.name">
            {{ p.name }}{{ p.status === 'offline' ? ' (离线)' : '' }}{{ p.network ? ' — ' + p.network : '' }}
          </option>
        </select>
      </div>

      <div class="fld"><label>打印代理主机</label>
        <div class="val">{{ proxyHost }}</div>
      </div>

      <div class="fld"><label>份数</label>
        <input type="number" v-model.number="form.copies" min="1" max="99">
      </div>

      <div class="fld"><label>布局</label>
        <div class="radios">
          <label :class="{ on: form.orientation === 'portrait' }"><input type="radio" value="portrait" v-model="form.orientation"> 纵向</label>
          <label :class="{ on: form.orientation === 'landscape' }"><input type="radio" value="landscape" v-model="form.orientation"> 横向</label>
        </div>
      </div>

      <div class="fld"><label>页面 <span class="dim">共 {{ fileInfo?.page_count || '?' }} 页</span></label>
        <div class="radios">
          <label :class="{ on: form.page_mode === 'all' }"><input type="radio" value="all" v-model="form.page_mode"> 全部</label>
          <label :class="{ on: form.page_mode === 'range' }"><input type="radio" value="range" v-model="form.page_mode"> 指定页码</label>
        </div>
        <input v-if="form.page_mode === 'range'" type="text" v-model="form.page_range" placeholder="1-5, 8, 11-13" class="mt6">
      </div>

      <div class="fld"><label>双面打印</label>
        <select v-model="form.duplex">
          <option value="simplex">单面打印 — 仅单面打印</option>
          <option value="duplex_long_edge" :disabled="!currentPrinter?.duplex_supported">双面打印 — 长边翻转</option>
          <option value="duplex_short_edge" :disabled="!currentPrinter?.duplex_supported">双面打印 — 短边翻转</option>
        </select>
        <div v-if="currentPrinter && !currentPrinter.duplex_supported" class="warn">⚠ 不支持双面打印</div>
      </div>

      <div class="fld"><label>纸张大小</label>
        <select v-model="form.paper_size">
          <option v-for="s in (currentPrinter?.paper_sizes || ['A4'])" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>

      <div class="fld"><label>缩放</label>
        <select v-model="form.scale_mode">
          <option value="actual">无打印缩放</option>
          <option value="fit_page">将工作表打印在一页</option>
          <option value="fit_width">将所有列打印在一页</option>
          <option value="fit_height">将所有行打印在一页</option>
          <option value="custom">自定义缩放</option>
        </select>
        <input v-if="form.scale_mode === 'custom'" type="number" v-model.number="form.scale_percent" min="10" max="400" class="mt6">
      </div>

      <div class="fld"><label>页边距</label>
        <select v-model="form.margin_preset">
          <option value="custom">自定义</option>
          <option value="normal">常规</option>
          <option value="narrow">窄</option>
          <option value="wide">宽</option>
        </select>
        <div v-if="form.margin_preset === 'custom'" class="margin-grid mt6">
          <label>上 <input type="number" v-model.number="form.margin_top_mm" min="0" max="50" step="0.5"></label>
          <label>右 <input type="number" v-model.number="form.margin_right_mm" min="0" max="50" step="0.5"></label>
          <label>下 <input type="number" v-model.number="form.margin_bottom_mm" min="0" max="50" step="0.5"></label>
          <label>左 <input type="number" v-model.number="form.margin_left_mm" min="0" max="50" step="0.5"></label>
        </div>
      </div>

      <!-- 打印机告警 -->
      <div v-if="currentPrinter?.warnings?.length" class="printer-alerts">
        <div v-for="(w, i) in currentPrinter.warnings" :key="i"
          :class="['alert-item', w.level === 'error' ? 'alert-error' : 'alert-warn']">
          ⚠ {{ w.message }}
        </div>
      </div>

      <div class="status" :class="{ off: !online }">
        {{ online ? '✅ 已连接打印代理，可提交打印' : '❌ 代理离线' }}
      </div>
    </div>

    <div class="ft">
      <button class="pri" :disabled="!canSubmit" @click="$emit('submit', form)">{{ submitting ? '提交中...' : '打印' }}</button>
      <div class="row">
        <button class="sec" @click="$emit('back')">重新上传</button>
        <button class="sec" @click="$emit('back')">取消</button>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import type { FileInfo, PreviewOptions } from '../api/files'
import type { Printer } from '../api/printers'
import type { PrintParams } from '../api/print'

const props = defineProps<{
  fileInfo: FileInfo | null
  printers: Printer[]
  proxyHost: string
  online: boolean
  submitting: boolean
}>()

type PrintFormData = Omit<PrintParams, 'file_id'>

const emit = defineEmits<{
  submit: [params: PrintFormData]
  back: []
  'update:preview-options': [options: PreviewOptions]
}>()

const form = reactive({
  printer_name: (props.printers.find(p => p.is_default) || props.printers[0])?.name || '',
  copies: 1,
  orientation: 'portrait' as 'portrait' | 'landscape',
  page_mode: 'all' as 'all' | 'range',
  page_range: '',
  duplex: 'simplex' as 'simplex' | 'duplex_long_edge' | 'duplex_short_edge',
  paper_size: 'A4',
  scale_mode: 'fit_width' as 'fit_width' | 'fit_page' | 'fit_height' | 'actual' | 'custom',
  scale_percent: 100,
  margin_preset: 'custom' as 'normal' | 'narrow' | 'wide' | 'custom',
  margin_top_mm: 10,
  margin_right_mm: 10,
  margin_bottom_mm: 10,
  margin_left_mm: 10,
})

const currentPrinter = computed(() => props.printers.find(p => p.name === form.printer_name))
const canSubmit = computed(() => props.online && !props.submitting && !!form.printer_name)
const marginPresets = {
  normal: { margin_top_mm: 25.4, margin_right_mm: 19.1, margin_bottom_mm: 25.4, margin_left_mm: 19.1 },
  narrow: { margin_top_mm: 19.1, margin_right_mm: 6.4, margin_bottom_mm: 19.1, margin_left_mm: 6.4 },
  wide: { margin_top_mm: 25.4, margin_right_mm: 25.4, margin_bottom_mm: 25.4, margin_left_mm: 25.4 },
  custom: { margin_top_mm: 10, margin_right_mm: 10, margin_bottom_mm: 10, margin_left_mm: 10 },
} as const

// 打印机列表加载完成后，自动选第一个
watch(() => props.printers, (list) => {
  if (list.length > 0 && !list.find(p => p.name === form.printer_name)) {
    const dflt = list.find(p => p.is_default) || list[0]
    form.printer_name = dflt.name
    form.paper_size = (dflt.paper_sizes && dflt.paper_sizes[0]) || 'A4'
  }
})

// 仅监听会联动预览的关键字段，避免 deep watch 全量 form
watch(() => form.margin_preset, (preset) => {
  if (preset === 'custom') return
  Object.assign(form, marginPresets[preset])
})

function previewOptions(): PreviewOptions {
  return {
    orientation: form.orientation,
    scale_mode: form.scale_mode,
    scale_percent: Number(form.scale_percent) || 100,
    margin_preset: form.margin_preset,
    margin_top_mm: Number(form.margin_top_mm) || 0,
    margin_right_mm: Number(form.margin_right_mm) || 0,
    margin_bottom_mm: Number(form.margin_bottom_mm) || 0,
    margin_left_mm: Number(form.margin_left_mm) || 0,
  }
}

watch(
  () => [
    form.orientation,
    form.scale_mode,
    form.scale_percent,
    form.margin_preset,
    form.margin_top_mm,
    form.margin_right_mm,
    form.margin_bottom_mm,
    form.margin_left_mm,
  ] as const,
  () => emit('update:preview-options', previewOptions()),
  { immediate: true },
)

function extIcon(ext?: string) {
  const m: Record<string,string> = { '.pdf':'📕', '.docx':'📘', '.jpg':'🖼️', '.jpeg':'🖼️', '.png':'🖼️' }
  return m[ext?.toLowerCase() || ''] || '📎'
}
function fmtSize(b?: number) {
  if (!b) return '—'
  if (b < 1024) return b + ' B'
  if (b < 1048576) return (b / 1024).toFixed(1) + ' KB'
  return (b / 1048576).toFixed(1) + ' MB'
}
</script>

<style scoped>
.sidebar { width: 340px; min-width: 340px; height: 100vh; background: #fafafa; display: flex; flex-direction: column; border-right: 1px solid #e2e8f0; }
.hd { padding: 18px 20px 14px; border-bottom: 1px solid #e2e8f0; background: #fff; }
.hd h1 { font-size: 18px; font-weight: 700; } .hd p { font-size: 11px; color: #64748b; }
.body { flex: 1; padding: 14px 20px; overflow-y: auto; }
.card { display: flex; gap: 10px; align-items: center; background: #f0f7ff; border: 1px solid #bfdbfe; padding: 12px; border-radius: 8px; margin-bottom: 16px; }
.c-icon { font-size: 24px; } .c-name { font-size: 13px; font-weight: 600; word-break: break-all; } .c-meta { font-size: 11px; color: #64748b; }
.fld { margin-bottom: 12px; }
.fld label { font-size: 11px; font-weight: 600; color: #64748b; display: block; margin-bottom: 4px; text-transform: uppercase; letter-spacing: .3px; }
.fld .dim { font-weight: 400; text-transform: none; }
select, input[type=number], input[type=text] { width: 100%; padding: 7px 10px; font-size: 13px; border: 1px solid #e2e8f0; border-radius: 6px; background: #fff; color: #1e293b; font-family: inherit; }
.margin-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.margin-grid label { display: grid; grid-template-columns: 22px 1fr; align-items: center; gap: 4px; font-size: 12px; color: #475569; text-transform: none; letter-spacing: 0; margin: 0; }
.margin-grid input[type=number] { padding: 6px 8px; }
.val { font-size: 13px; padding: 7px 10px; background: #f1f5f9; border-radius: 6px; }
.radios { display: flex; gap: 6px; }
.radios.col { flex-direction: column; }
.radios label { flex: 1; text-align: center; padding: 7px 4px; border: 1px solid #e2e8f0; border-radius: 6px; font-size: 12px; cursor: pointer; background: #fff; }
.radios.col label { text-align: left; padding-left: 10px; }
.radios label.on { border-color: #2563eb; background: #eff6ff; color: #2563eb; font-weight: 600; }
.radios input[type=radio] { display: none; }
.mt6 { margin-top: 6px; } .mt4 { margin-top: 4px; }
.warn { font-size: 11px; color: #dc2626; margin-top: 4px; }
.status { padding: 8px 12px; border-radius: 6px; font-size: 12px; background: #f0fdf4; color: #166534; text-align: center; margin-top: 12px; }
.status.off { background: #fef2f2; color: #991b1b; }
.printer-alerts { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; }
.alert-item { padding: 8px 10px; border-radius: 6px; font-size: 12px; font-weight: 600; }
.alert-error { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }
.alert-warn { background: #fffbeb; color: #92400e; border: 1px solid #fde68a; }
.ft { padding: 14px 20px; border-top: 1px solid #e2e8f0; background: #fff; display: flex; flex-direction: column; gap: 8px; }
.row { display: flex; gap: 8px; } .row button { flex: 1; }
.pri { padding: 9px 14px; border: none; border-radius: 6px; background: #2563eb; color: #fff; font-size: 13px; font-weight: 600; cursor: pointer; }
.pri:disabled { opacity: .45; cursor: not-allowed; }
.sec { padding: 9px 14px; border: 1px solid #e2e8f0; border-radius: 6px; background: #fff; color: #1e293b; font-size: 13px; font-weight: 600; cursor: pointer; }
</style>
