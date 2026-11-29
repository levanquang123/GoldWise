import type { Product, TradeType } from './api'

export type TradeUnit = 'chi' | 'luong' | 'gram'
export type SentenceDraft = {
  kind: TradeType
  productId: string
  date: string
  unit: TradeUnit | ''
  quantity: string
  price: string
  fee: string
  questions: string[]
}

const numeral = '[0-9]+(?:[.,][0-9]+)*'
const units = 'chi|luong|gram|g'
const currency = 'trieu|tr|nghin|ngan|k|vnd|dong|d|₫'
const amount = String.raw`(${numeral})(?:\s*(${currency})(?![a-z\d]))?`
const normalize = (value: string) => value.toLowerCase().normalize('NFD')
  .replace(/\p{M}/gu, '').replace(/đ/g, 'd').replace(/−/g, '-').replace(/\s+/g, ' ').trim()

function unitOf(value: string): TradeUnit {
  return value === 'g' || value === 'gram' ? 'gram' : value === 'chi' ? 'chi' : 'luong'
}

function decimal(value: string, grouped: boolean) {
  if (grouped && /^\d{1,3}(?:\.\d{3})+(?:,\d{1,6})?$/.test(value)) {
    return value.replaceAll('.', '').replace(',', '.')
  }
  if (grouped && /^\d{1,3}(?:,\d{3})+(?:\.\d{1,6})?$/.test(value)) return value.replaceAll(',', '')
  return /^\d+(?:[.,]\d{1,6})?$/.test(value) ? value.replace(',', '.') : ''
}

function scaled(value: string): bigint {
  const [whole, fraction = ''] = value.split('.')
  return BigInt(whole + fraction.padEnd(6, '0'))
}

function plain(value: bigint): string {
  const digits = value.toString().padStart(7, '0')
  const fraction = digits.slice(-6).replace(/0+$/, '')
  return digits.slice(0, -6) + (fraction ? '.' + fraction : '')
}

function moneyMicros(value: string, suffix: string | undefined): bigint | undefined {
  const factor = suffix === 'trieu' || suffix === 'tr' ? 1_000_000n
    : suffix === 'nghin' || suffix === 'ngan' || suffix === 'k' ? 1_000n : 1n
  if (factor !== 1n && /^\d{1,3}\.\d{3}$/.test(value)) return undefined
  const normalized = decimal(value, factor === 1n)
  return normalized ? scaled(normalized) * factor : undefined
}

function tradeDate(text: string, today: string): string {
  const iso = [...text.matchAll(/\b(\d{4})-(\d{2})-(\d{2})\b/g)]
  const local = [...text.matchAll(/\b(\d{1,2})\/(\d{1,2})\/(\d{4})\b/g)]
  const relative = [...text.matchAll(/\bhom (nay|qua)\b/g)]
  if (iso.length + local.length + relative.length > 1) return ''
  if (/\b(hom kia|tuan truoc|thang truoc|ngay mai|hom truoc)\b/.test(text)) return ''
  if (relative[0]?.[1] === 'qua') {
    return new Date(Date.parse(today + 'T00:00:00Z') - 86_400_000).toISOString().slice(0, 10)
  }
  if (relative.length) return today
  const date = iso[0]?.[0] ?? (local.length ? [local[0][3], local[0][2].padStart(2, '0'), local[0][1].padStart(2, '0')].join('-') : '')
  if (!date) return /\bngay\s+\d/.test(text) || /\b\d{1,2}\/\d{1,2}\b/.test(text) ? '' : today
  const parsed = new Date(date + 'T00:00:00Z')
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().startsWith(date) && date <= today ? date : ''
}

export function parseTradeSentence(input: string, products: Product[], today: string): SentenceDraft | null {
  const text = normalize(input)
  const actions = [...text.matchAll(/\b(mua|ban)\b/g)]
  if (actions.length !== 1 || /[?]|\b(se|dinh|muon|neu|chua|co nen|du kien|gia su|khong mua|khong ban)\b/.test(text)) return null
  const kind = actions[0][1] === 'mua' ? 'BUY' : 'SELL'
  const questions: string[] = []
  const feeMatch = text.match(/\b(?:phi|tien cong)\b/)
  const feeStart = feeMatch?.index === undefined ? text.length : feeMatch.index
  const tradeText = text.slice(0, feeStart).replace(/\bkhong\s*$/, '').trimEnd()
  const feeText = text.slice(feeStart)

  const quantityMatches = [...tradeText.matchAll(new RegExp(String.raw`\b(${numeral})\s*(${units})\b`, 'g'))]
    .filter(match => !/[-/\d.,]$/.test(tradeText.slice(0, match.index)))
  const size = quantityMatches.length === 1 ? quantityMatches[0] : undefined
  const unit = size ? unitOf(size[2]) : ''
  const quantity = size ? decimal(size[1], false) : ''
  if (!quantity || scaled(quantity) <= 0n) questions.push('Khối lượng bao nhiêu chỉ, lượng hoặc gram?')

  const direct = [...tradeText.matchAll(new RegExp(String.raw`(?<![\w.,+-])${amount}\s*(?:/\s*|(?:moi|mot|tren)\s+)(${units})\b`, 'g'))]
  const stated = [...tradeText.matchAll(new RegExp(String.raw`\bdon gia\s*[:=]?\s*${amount}(?![a-z\d]|[.,]\d)`, 'g'))]
  const totals = [...tradeText.matchAll(new RegExp(String.raw`\btong(?:\s+(?:so tien|tien|cong))?\s*[:=]?\s*${amount}(?![a-z\d]|[.,]\d)`, 'g'))]
  let price = ''
  if (totals.length === 0 && direct.length === 1 && stated.length <= 1 && unitOf(direct[0][3]) === unit) {
    const value = moneyMicros(direct[0][1], direct[0][2])
    const labelled = stated[0] ? moneyMicros(stated[0][1], stated[0][2]) : value
    if (value && value === labelled) price = plain(value)
  } else if (totals.length === 0 && direct.length === 0 && stated.length === 1 && size && !/\bdon gia\b[^,;]*\//.test(tradeText)) {
    const value = moneyMicros(stated[0][1], stated[0][2])
    if (value) price = plain(value)
  } else if (totals.length === 1 && direct.length === 0 && stated.length === 0 && quantity && scaled(quantity) > 0n &&
    !/\b(gom|ca|sau|da tinh|bao gom)\s+phi\b/.test(text)) {
    const total = moneyMicros(totals[0][1], totals[0][2])
    const qty = scaled(quantity)
    if (total !== undefined && total > 0n && (total * 1_000_000n) % qty === 0n) price = plain(total * 1_000_000n / qty)
  }
  if (!price) questions.push('Mức giá đó là tổng tiền trước phí hay đơn giá? Kiểm tra và điền đơn giá theo đơn vị đã chọn.')

  let fee = ''
  const fees = [...feeText.matchAll(new RegExp(String.raw`\b(?:phi|tien cong)\s*[:=]?\s*${amount}(?![a-z\d]|[.,]\d)`, 'g'))]
  const noFee = /\b(khong (?:mat |co )?phi|phi\s+(?:khong|mien))\b/.test(text)
  const feeValue = fees.length === 1 ? moneyMicros(fees[0][1], fees[0][2]) : undefined
  if (noFee && fees.length === 0) fee = '0'
  if (!noFee && feeValue !== undefined && feeValue % 10_000n === 0n) fee = plain(feeValue)
  if (fee === '') questions.push('Phí bao nhiêu? Điền 0 nếu giao dịch miễn phí.')

  const sjc = /\bsjc\b/.test(text) && !/\b(nhan|pnj|doji|btmc|phu quy|ha noi|da nang|hai phong|can tho|hue)\b/.test(text)
  const matching = sjc ? products.filter(product =>
    normalize(product.brand) === 'sjc' && /\bmieng\b/.test(normalize(product.name)) &&
    /\b(?:ho chi minh|tphcm)\b/.test(normalize(product.region)),
  ) : []
  const productId = matching.length === 1 ? matching[0].id : ''
  if (!productId) questions.push('Chọn đúng sản phẩm và khu vực của giao dịch.')

  const date = tradeDate(text, today)
  if (!date) questions.push('Giao dịch diễn ra ngày nào?')
  return { kind, productId, date, unit, quantity: quantity && scaled(quantity) > 0n ? quantity : '', price, fee, questions }
}
