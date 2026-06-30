export interface PrinterWarning {
  message: string
  level: string
}

export interface Printer {
  name: string
  status: string
  is_default: boolean
  duplex_supported: boolean
  paper_sizes: string[]
  color_supported: boolean
  port?: string
  ip?: string
  network?: string
  alerts?: string[]
  warnings?: PrinterWarning[]
}

export interface PrintersResult {
  success: boolean
  proxy_host: string
  printers: Printer[]
}

export interface StatusResult {
  success: boolean
  status: string
  proxy_host: string
  message: string
}

async function safeJson(r: Response) {
  try { return await r.json() }
  catch { return { success: false, proxy_host: '', printers: [] as Printer[], status: 'offline', message: '' } }
}

export async function getPrinters(): Promise<PrintersResult> {
  const r = await fetch('/api/printers')
  return (await safeJson(r)) as PrintersResult
}

export async function getStatus(): Promise<StatusResult> {
  const r = await fetch('/api/status')
  return (await safeJson(r)) as StatusResult
}
