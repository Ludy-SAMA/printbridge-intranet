export interface UploadResult {
  success: boolean
  file_id: string
  file_name: string
  file_ext: string
  page_count: number
  preview_url: string
  message: string
}

export interface FileInfo {
  success: boolean
  file_id: string
  file_name: string
  file_ext: string
  file_size: number
  page_count: number
  preview_url: string
}

export interface PreviewOptions {
  orientation: 'portrait' | 'landscape'
  scale_mode: 'fit_width' | 'fit_page' | 'fit_height' | 'actual' | 'custom'
  scale_percent: number
  margin_preset: 'normal' | 'narrow' | 'wide' | 'custom'
  margin_top_mm: number
  margin_right_mm: number
  margin_bottom_mm: number
  margin_left_mm: number
}

async function safeJson(r: Response) {
  try { return await r.json() }
  catch { throw new Error(`服务器错误 (${r.status})`) }
}

export async function uploadFile(file: File): Promise<UploadResult> {
  const form = new FormData()
  form.append('file', file)
  const r = await fetch('/api/files/upload', { method: 'POST', body: form })
  const d = await safeJson(r)
  if (!r.ok || !d.success) throw new Error(d.message || d.detail || '上传失败')
  return d as UploadResult
}

export function buildPreviewQuery(options: PreviewOptions): URLSearchParams {
  return new URLSearchParams({
    orientation: options.orientation,
    scale_mode: options.scale_mode,
    scale_percent: String(options.scale_percent),
    margin_preset: options.margin_preset,
    margin_top_mm: String(options.margin_top_mm),
    margin_right_mm: String(options.margin_right_mm),
    margin_bottom_mm: String(options.margin_bottom_mm),
    margin_left_mm: String(options.margin_left_mm),
  })
}

export async function getFileInfo(fileId: string, options: PreviewOptions): Promise<FileInfo> {
  const query = buildPreviewQuery(options)
  const r = await fetch(`/api/files/info/${fileId}?${query.toString()}`)
  const d = await safeJson(r)
  if (!r.ok || !d.success) throw new Error(d.message || '文件不存在')
  return d as FileInfo
}

export function getPreviewUrl(fileId: string): string {
  return `/api/files/preview/${fileId}`
}
