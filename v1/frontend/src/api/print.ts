export interface PrintParams {
  file_id: string
  printer_name: string
  copies: number
  orientation: 'portrait' | 'landscape'
  page_mode: 'all' | 'range'
  page_range: string
  duplex: 'simplex' | 'duplex_long_edge' | 'duplex_short_edge'
  paper_size: string
  scale_mode: 'fit_width' | 'fit_page' | 'fit_height' | 'actual' | 'custom'
  scale_percent: number
  margin_preset: 'normal' | 'narrow' | 'wide' | 'custom'
  margin_top_mm: number
  margin_right_mm: number
  margin_bottom_mm: number
  margin_left_mm: number
}

export interface PrintResult {
  success: boolean
  job_id: string
  message: string
}

async function safeJson(r: Response) {
  try { return await r.json() }
  catch { throw new Error(`服务器响应异常 (${r.status})`) }
}

export async function submitPrint(params: PrintParams): Promise<PrintResult> {
  const r = await fetch('/api/print', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  const d = await safeJson(r)
  if (!r.ok || !d.success) throw new Error(d.message || d.detail || '打印失败')
  return d as PrintResult
}
