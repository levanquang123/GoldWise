export type Product = { id: string; name: string; brand: string; gold_type: string; region: string }
export type User = { id: string; email: string; full_name: string }
export type TradeType = 'BUY' | 'SELL'
export type DecimalValue = `${number}`
export type Trade = {
  id: number; product_id: string; type: TradeType; quantity_gram: DecimalValue
  unit_price: DecimalValue; fee: DecimalValue; transaction_date: string
}
export type Portfolio = {
  cost: DecimalValue; realized_pl: DecimalValue; market_value: DecimalValue | null
  unrealized_pl: DecimalValue | null; total_pl: DecimalValue | null
  holdings: {
    product_id: string; quantity_gram: DecimalValue; cost: DecimalValue
    average_cost_per_gram: DecimalValue; market_value: DecimalValue | null
    market_status: 'current' | 'stale' | 'unavailable'; quote_observed_at: string | null
  }[]
}

const origin = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

export const apiUrl = (path: string) => origin + '/api/v1' + path

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

export async function api<T>(
  path: string, options: { session?: boolean; accountId?: string; method?: string; body?: object; signal?: AbortSignal } = {},
): Promise<T> {
  const headers = new Headers()
  if (options.accountId) headers.set('X-GoldWise-Account', options.accountId)
  if (options.body) headers.set('Content-Type', 'application/json')
  const response = await fetch(apiUrl(path), {
    method: options.method,
    body: options.body ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
    credentials: options.session ? 'include' : 'omit',
    headers,
    cache: 'no-store',
  })
  if (response.status === 204) return undefined as T
  const data = await response.json()
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail
      : Array.isArray(data.detail) ? data.detail[0]?.msg : undefined
    throw new ApiError(response.status, detail || 'Yêu cầu chưa thực hiện được.')
  }
  return data as T
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : 'Không kết nối được máy chủ. Vui lòng thử lại.'
}
