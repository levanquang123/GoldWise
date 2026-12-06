import { StrictMode, useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { api, ApiError, errorMessage, type DecimalValue, type Portfolio, type Product, type Trade, type TradeType, type User } from './api'
import { streamAssistant } from './assistantStream'
import { Market } from './Market'
import { EvaluationPage, ForecastImpact, ForecastPage } from './Forecast'
import { Overview } from './Overview'
import { PortfolioAllocation } from './PortfolioAllocation'
import { Icon } from './Icon'
import { displayPercent, gramsPerChi, gramsPerLuong, vietnamDay as formatDate, vietnamTimestamp } from './format'
import { ThemePicker } from './ThemePicker'
import { parseTradeSentence, type SentenceDraft, type TradeUnit } from './tradeSentence'
import './styles.css'

const moneyFormat = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const quantityFormat = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 6 })
const money = (value: DecimalValue | number | null) => value === null ? 'Chưa có báo giá' : moneyFormat.format(value) + ' ₫'
const signedMoneyFormat = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2, signDisplay: 'exceptZero' })
function ProfitValue({ value }: { value: DecimalValue | null }) {
  const sign = value === null ? 0 : Math.sign(Number(value))
  return <strong className={sign > 0 ? 'positive' : sign < 0 ? 'negative' : undefined}>
    {value === null ? money(value) : `${signedMoneyFormat.format(value)} ₫`}
  </strong>
}
function goldWeight(value: number | DecimalValue) {
  const grams = Number(value)
  const unit = grams >= gramsPerLuong ? 'lượng' : 'chỉ'
  return `${quantityFormat.format(grams / (unit === 'lượng' ? gramsPerLuong : gramsPerChi))} ${unit} · ${quantityFormat.format(grams)} g`
}
const dateFormat = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' })
function today() {
  const parts = Object.fromEntries(dateFormat.formatToParts(new Date()).map(part => [part.type, part.value]))
  return [parts.year, parts.month, parts.day].join('-')
}

function AccountForm({ onLogin }: { onLogin: () => void }) {
  const [registering, setRegistering] = useState(false)
  const [email, setEmail] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [confirmationError, setConfirmationError] = useState(false)
  const [notice, setNotice] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    const credentials = { email: fields.get('email'), password: fields.get('password') }
    setError('')
    setConfirmationError(false)
    setNotice('')
    if (registering && credentials.password !== fields.get('confirmation')) {
      setConfirmationError(true)
      form.querySelector<HTMLInputElement>('[name="confirmation"]')?.focus()
      return
    }
    setBusy(true)
    try {
      if (registering) {
        await api('/auth/register', { method: 'POST', body: { ...credentials, full_name: fields.get('full_name') } })
        setRegistering(false)
        setShowPassword(false)
        setNotice('Đã tạo tài khoản. Bạn có thể đăng nhập.')
      } else {
        await api('/auth/session', { method: 'POST', body: credentials, session: true })
        onLogin()
      }
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card account" aria-labelledby="account-title">
      <div className="account-title"><span className="icon-tile"><Icon name="gold" /></span>
        <h1 id="account-title">{registering ? 'Đăng ký tài khoản' : 'Đăng nhập'}</h1>
      </div>
      <p>{registering ? 'Tạo tài khoản để theo dõi danh mục vàng và lãi/lỗ cá nhân.' : 'Xem danh mục vàng cá nhân và lịch sử giao dịch của bạn.'}</p>
      {notice && <p className="account-success" role="status">{notice}</p>}
      <form key={String(registering)} onSubmit={submit} aria-busy={busy}>
        {registering && <label>Họ và tên<input name="full_name" autoComplete="name" maxLength={100} required /></label>}
        <label>Email<input name="email" type="email" value={email} onChange={event => setEmail(event.target.value)}
          autoComplete="username" required maxLength={254} /></label>
        <div className="account-password">
          <label htmlFor="account-password">Mật khẩu</label>
          <div className="password-field">
            <input id="account-password" name="password" type={showPassword ? 'text' : 'password'}
              autoComplete={registering ? 'new-password' : 'current-password'} required minLength={registering ? 8 : 1}
              maxLength={128} aria-describedby={registering ? 'password-rule' : undefined} />
            <button type="button" className="account-link" aria-controls="account-password" aria-pressed={showPassword}
              aria-label="Hiện mật khẩu" onClick={() => setShowPassword(value => !value)}>{showPassword ? 'Ẩn' : 'Hiện'}</button>
          </div>
          {registering && <p className="account-hint" id="password-rule">Từ 8 đến 128 ký tự.</p>}
        </div>
        {registering && <div className="account-password">
          <label htmlFor="account-confirmation">Xác nhận mật khẩu</label>
          <input id="account-confirmation" name="confirmation" type="password" autoComplete="new-password" required maxLength={128}
            aria-invalid={confirmationError} aria-describedby={confirmationError ? 'password-mismatch' : undefined}
            onChange={() => setConfirmationError(false)} />
          {confirmationError && <p className="error" id="password-mismatch" role="alert">Mật khẩu xác nhận chưa khớp.</p>}
        </div>}
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" disabled={busy}>{busy ? 'Đang xử lý…' : registering ? 'Đăng ký' : 'Đăng nhập'}</button>
      </form>
      <div className="account-switch">
        <span>{registering ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'}</span>
        <button type="button" className="account-link" disabled={busy} onClick={() => {
          setRegistering(!registering)
          setShowPassword(false)
          setConfirmationError(false)
          setError('')
          setNotice('')
        }}>{registering ? 'Quay lại đăng nhập' : 'Đăng ký ngay'}</button>
      </div>
    </section>
  )
}

function TradeForm({ products, editing, busy, confirmDisabled = false, initialTrade, sentenceDraft, reviewOnly = false, onSave, onCancel }: {
  products: Product[]; editing: Trade | null; busy: boolean; initialTrade?: TradeType
  sentenceDraft?: SentenceDraft
  confirmDisabled?: boolean; reviewOnly?: boolean
  onSave: (body: object) => void; onCancel?: () => void
}) {
  const [unit, setUnit] = useState<string>(sentenceDraft?.unit ?? (initialTrade ? 'chi' : 'gram'))
  const [kind, setKind] = useState(sentenceDraft?.kind ?? editing?.type ?? initialTrade ?? 'BUY')
  const [quantity, setQuantity] = useState<string>(sentenceDraft?.quantity ?? editing?.quantity_gram ?? '')
  const [price, setPrice] = useState<string>(sentenceDraft?.price ?? editing?.unit_price ?? '')
  const [fee, setFee] = useState<string>(sentenceDraft?.fee ?? editing?.fee ?? '0')
  const units: Record<string, string> = { gram: 'gram', chi: 'chỉ', luong: 'lượng', '': 'chọn đơn vị' }
  const total = reviewOnly ? 0 : Number(quantity) * Number(price) + (kind === 'BUY' ? 1 : -1) * Number(fee)
  const hasTotal = !reviewOnly && Number(quantity) > 0 && Number(price) > 0 && fee !== '' && Number(fee) >= 0 && Number.isFinite(total)
  return (
    <form className="trade-form" onSubmit={(event) => {
      event.preventDefault()
      if (busy || confirmDisabled) return
      onSave(Object.fromEntries(new FormData(event.currentTarget)))
    }}>
      <label>Sản phẩm<select name="product_id" required defaultValue={sentenceDraft?.productId ?? editing?.product_id ?? products[0]?.id}>
        {sentenceDraft && <option value="" disabled>Chọn sản phẩm</option>}
        {products.map(product => <option key={product.id} value={product.id}>{product.name} · {product.region}</option>)}
      </select></label>
      <label>Loại<select name="type" value={kind} onChange={event => setKind(event.target.value === 'SELL' ? 'SELL' : 'BUY')}><option value="BUY">Mua</option><option value="SELL">Bán</option></select></label>
      <label>Ngày giao dịch<input name="transaction_date" type="date" max={today()} defaultValue={sentenceDraft?.date ?? editing?.transaction_date ?? today()} required /></label>
      <label>Đơn vị<select name="unit" required value={unit} onChange={event => {
        if ((quantity || price) && !window.confirm('Đổi đơn vị sẽ xóa khối lượng và đơn giá đang nhập. Tiếp tục?')) return
        setUnit(event.target.value)
        setQuantity('')
        setPrice('')
      }}>{sentenceDraft && <option value="" disabled>Chọn đơn vị</option>}<option value="gram">Gram</option><option value="chi">Chỉ</option><option value="luong">Lượng</option></select></label>
      <label>Khối lượng ({units[unit]})<input name="quantity" type="number" min="0.000001" step="0.000001" required value={quantity} onChange={event => setQuantity(event.target.value)} /></label>
      <label>Đơn giá (₫/{units[unit]})<input name="unit_price" type="number" min="0.000001" step="0.000001" required value={price} onChange={event => setPrice(event.target.value)} /></label>
      <label>Phí (₫)<input name="fee" type="number" min="0" step="0.01" required value={fee} onChange={event => setFee(event.target.value)} /></label>
      <div className="trade-submit">
        {!reviewOnly && <output className="trade-total">{kind === 'BUY' ? 'Ước tính tiền trả' : 'Ước tính tiền thu'} <strong>{hasTotal ? moneyFormat.format(total) + ' ₫' : '—'}</strong></output>}
        <div className="actions"><button disabled={busy || confirmDisabled || !products.length}>{reviewOnly ? 'Xem lại giao dịch' : busy ? 'Đang lưu…' : editing ? 'Lưu thay đổi' : sentenceDraft ? 'Xác nhận lưu giao dịch' : 'Lưu giao dịch'}</button>
          {onCancel && <button type="button" className="secondary" onClick={onCancel} disabled={busy}>Hủy</button>}</div>
      </div>
    </form>
  )
}

function TradeSentence({ products, busy, onSave, onCancel }: {
  products: Product[]; busy: boolean; onSave: (body: object) => void; onCancel: () => void
}) {
  const [input, setInput] = useState('')
  const [parsed, setParsed] = useState<{ draft: SentenceDraft; revision: number }>()
  const [error, setError] = useState('')

  function createDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const draft = parseTradeSentence(input, products, today())
    if (!draft) {
      setParsed(undefined)
      setError('Hãy nhập một giao dịch mua hoặc bán đã thực hiện trong mỗi câu.')
      return
    }
    setError('')
    setParsed(previous => ({ draft, revision: (previous?.revision ?? 0) + 1 }))
  }

  return <div className="trade-sentence">
    <form className="sentence-form" onSubmit={createDraft}>
      <label>Câu ghi giao dịch bằng tiếng Việt
        <textarea value={input} onChange={event => { setInput(event.target.value); setParsed(undefined); setError('') }}
          rows={3} maxLength={300} required disabled={busy}
          placeholder="Hôm qua mua 2 chỉ SJC, 12 triệu một chỉ, phí 50 nghìn." />
      </label>
      <div className="actions"><button type="submit" disabled={busy || !input.trim()}>{parsed ? 'Tạo lại bản nháp' : 'Tạo bản nháp'}</button>
        {!parsed && <button type="button" className="secondary" onClick={onCancel} disabled={busy}>Hủy</button>}</div>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    {parsed && <div className="sentence-draft">
      <h4>Bản nháp giao dịch</h4>
      {parsed.draft.questions.length > 0 ? <ul className="notice">
        {parsed.draft.questions.map(question => <li key={question}>{question}</li>)}
      </ul> : <p role="status">Kiểm tra các ô bên dưới trước khi lưu.</p>}
      <TradeForm key={parsed.revision} products={products} editing={null} sentenceDraft={parsed.draft}
        busy={busy} onSave={onSave} onCancel={onCancel} />
    </div>}
  </div>
}

type AssistantDraft = {
  product_id: string; type: TradeType; quantity: string; unit: TradeUnit
  unit_price: string; fee: string; transaction_date: string
}

function AssistantMessage({ text }: { text: string }) {
  const inline = (line: string) => line.split(/(\*\*[^*]+\*\*)/).map((part, index) =>
    part.startsWith('**') && part.endsWith('**') ? <b key={index}>{part.slice(2, -2)}</b> : part)
  const lines = text.split('\n').map(line => line.replace(/^Mô hình Naive · (?=iGold chốt ngày )/, ''))
  const sources = new Map<string, { host: string; number: number }>()
  const sourceRows = new Map<number, { url: string; number: number }>()
  for (let row = 1; row < lines.length; row++) {
    const current = /^\s*Nguồn ([\w.-]+) · (.+?)\s*$/.exec(lines[row])
    if (!current || !lines[row - 1].trimStart().startsWith('- ')) continue
    const [, host, content] = current
    const link = /^\[https?:\/\/[^\]]+\]\((https?:\/\/\S+)\)$/.exec(content)?.[1] ?? content
    if (!/^https?:\/\/[^\s<>]+$/i.test(link)) continue
    try {
      const url = new URL(link)
      if (url.hostname !== host.toLowerCase() || url.username || url.password) continue
      const source = sources.get(url.href) ?? { host, number: sources.size + 1 }
      sources.set(url.href, source)
      sourceRows.set(row, { url: url.href, number: source.number })
    } catch {
      continue
    }
  }
  const cells = (row: string) => row.trim().slice(1, -1).split('|').map(value => value.trim())
  const blocks = []
  for (let row = 0; row < lines.length; row++) {
    if (sourceRows.has(row)) continue
    const line = lines[row].trim()
    if (line.startsWith('|') && line.endsWith('|') && /^\|(?:\s*:?-{3,}:?\s*\|)+$/.test(lines[row + 1]?.trim() ?? '')) {
      const header = cells(line)
      const rows: string[][] = []
      const start = row
      row++
      while (lines[row + 1]?.trim().startsWith('|') && lines[row + 1].trim().endsWith('|')) {
        row++
        rows.push(cells(lines[row]))
      }
      blocks.push(<div className="assistant-table" key={start}><table>
        <thead><tr>{header.map((cell, index) => <th scope="col" key={index}>{inline(cell)}</th>)}</tr></thead>
        <tbody>{rows.map((item, index) => <tr key={index}>{header.map((_, column) =>
          <td key={column}>{inline(item[column] ?? '')}</td>)}</tr>)}</tbody>
      </table></div>)
    } else {
      const source = sourceRows.get(row + 1)
      blocks.push(<div key={row}>{inline(line.replace(/^- /, '• '))}
        {source && <a className="assistant-citation" href={source.url} target="_blank" rel="noopener noreferrer"
          aria-label={"Mở nguồn " + source.number}>[{source.number}]</a>}
      </div>)
    }
  }
  return <div className="assistant-message">{blocks}
    {sources.size > 0 && <div className="assistant-sources">
      <span>Nguồn</span>
      {[...sources].map(([url, source]) => <a key={url} href={url} target="_blank" rel="noopener noreferrer">
        [{source.number}] {source.host}
      </a>)}
    </div>}
  </div>
}

type ChatTurn = { role: 'user' | 'assistant'; text: string }
type SavedChat = { id: string; title: string; updated_at: string; turns: number }
type SavedChatDetail = SavedChat & { messages: ChatTurn[] }
const chatHistoryPath = '/trade-assistant/history'
const sessionChangeKey = 'goldwise.session-changed'

function signalSessionChange() {
  try { localStorage.setItem(sessionChangeKey, crypto.randomUUID()) } catch { /* Browser storage may be unavailable. */ }
}

function TradeChat({ accountId, products, busy, expanded, onExpand, onMinimize, onSave, onChanged, onCancel, onExpired }: {
  accountId?: string; products: Product[]; busy: boolean; expanded: boolean
  onExpand: () => void; onMinimize: () => void
  onSave: (body: object) => void; onChanged: () => void; onCancel: () => void; onExpired: () => void
}) {
  type Provider = 'ollama' | 'portfolio' | 'gemini' | 'groq' | 'prices'
  const [provider, setProvider] = useState<Provider | undefined>(accountId ? undefined : 'prices')
  const [aiOnline, setAiOnline] = useState<boolean>()
  const [newTrade, setNewTrade] = useState<TradeType>()
  const [messages, setMessages] = useState<string[]>([])
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [saved, setSaved] = useState<SavedChat>()
  const [savedChats, setSavedChats] = useState<SavedChat[]>([])
  const [showHistory, setShowHistory] = useState(false)
  const [historyBusy, setHistoryBusy] = useState(Boolean(accountId))
  const [historyError, setHistoryError] = useState('')
  const [renameChat, setRenameChat] = useState<{ id: string; title: string }>()
  const [historyReload, setHistoryReload] = useState(0)
  const conversation = useRef<HTMLOListElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const [target, setTarget] = useState<{ value: Trade; operation: 'update' | 'delete' }>()
  const [review, setReview] = useState<{ token: string; review: string }>()
  const [input, setInput] = useState('')
  const [pending, setPending] = useState(false)
  const [phase, setPhase] = useState<string>()
  const [retry, setRetry] = useState<string>()
  const replyAbort = useRef<AbortController | undefined>(undefined)
  const mounted = useRef(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<{ value: SentenceDraft; revision: number }>()

  useEffect(() => {
    if (!accountId) return
    const controller = new AbortController()
    const options = { session: true, accountId, signal: controller.signal }
    setHistoryBusy(true)
    setHistoryError('')
    void api<SavedChat[]>(chatHistoryPath, options).then(async rows => {
      const latest = rows[0] ? await api<SavedChatDetail>(chatHistoryPath + '/' + rows[0].id, options) : undefined
      if (controller.signal.aborted) return
      setSavedChats(rows)
      setSaved(latest)
      setTurns(latest?.messages ?? [])
    }).catch(failure => {
      if (controller.signal.aborted) return
      if (failure instanceof ApiError && failure.status === 401) onExpired()
      else setHistoryError(errorMessage(failure))
    }).finally(() => { if (!controller.signal.aborted) setHistoryBusy(false) })
    return () => controller.abort()
  }, [accountId, onExpired, historyReload])

  useEffect(() => {
    if (!accountId) return
    const controller = new AbortController()
    const check = () => void api<{ provider: Provider | null; ai_online?: boolean }>('/trade-assistant/availability', {
      session: true, signal: controller.signal,
    }).then(result => {
      if (!controller.signal.aborted) {
        setProvider(result.provider ?? 'prices')
        if (result.provider !== 'groq' || typeof result.ai_online === 'boolean') {
          setAiOnline(result.ai_online)
        }
      }
    }).catch(() => {
      if (!controller.signal.aborted) {
        setProvider(previous => previous ?? 'prices')
        setAiOnline(previous => previous === undefined ? undefined : false)
      }
    })
    check()
    const timer = window.setInterval(check, 30_000)
    return () => { window.clearInterval(timer); controller.abort() }
  }, [accountId])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      replyAbort.current?.abort()
    }
  }, [])

  useEffect(() => {
    const list = conversation.current
    if (list) list.scrollTop = list.scrollHeight
  }, [turns, pending, phase])

  useEffect(() => {
    if (!composer.current) return
    composer.current.style.height = 'auto'
    composer.current.style.height = Math.min(composer.current.scrollHeight, 112) + 'px'
  }, [input, provider])

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void ask(input.trim())
  }

  async function ask(message: string, retrying = false) {
    if (!message || replyAbort.current || pending || busy || historyBusy || !provider ||
        (provider === 'gemini' && messages.length >= 8)) return
    composer.current?.focus({ preventScroll: true })
    if (!retrying) setTurns(previous => [...previous, { role: 'user', text: message }])
    setInput('')
    setError('')
    setRetry(undefined)
    const greeting = message.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/[!.?]+$/, '').trim()
    if (!accountId && !aiOnline && /^(?:(?:xin )?chao(?: ban| tro ly| goldwise)?|hello|hi)$/.test(greeting)) {
      setTurns(previous => [...previous, { role: 'assistant', text: 'Chào bạn!' }])
      return
    }
    const controller = new AbortController()
    replyAbort.current = controller
    setPending(true)
    setPhase('analysis')
    setReview(undefined)
    setDraft(undefined)
    setTarget(undefined)
    setNewTrade(undefined)
    try {
      let activeChat = saved
      if (accountId && !activeChat) {
        activeChat = await api<SavedChat>(chatHistoryPath, { session: true, accountId, method: 'POST', signal: controller.signal })
        if (controller.signal.aborted) return
        setSaved(activeChat)
      }
      const nextMessages = [...messages.slice(-7), message]
      type ChatReply = {
        reply: string; draft: AssistantDraft | null; accepted: boolean; reset_context: boolean
        target: Trade | null; operation: 'update' | 'delete' | null; ai_online?: boolean | null
      }
      const result = accountId
        ? await streamAssistant<ChatReply>(accountId, nextMessages, controller.signal, next => {
          if (!controller.signal.aborted) setPhase(next)
        }, activeChat) : await api<ChatReply>('/trade-assistant/prices', {
          method: 'POST', body: { messages: nextMessages }, signal: controller.signal,
        })
      if (controller.signal.aborted) return
      if (activeChat) setSaved({ ...activeChat, turns: activeChat.turns + 1 })
      if (typeof result.ai_online === 'boolean') {
        setAiOnline(result.ai_online)
      }
      if (result.accepted) {
        setMessages(result.reset_context ? [] : nextMessages)
        setTarget(result.target && result.operation ? { value: result.target, operation: result.operation } : undefined)
        setReview(undefined)
        setNewTrade(undefined)
        setDraft(previous => result.draft ? ({
          revision: (previous?.revision ?? 0) + 1,
          value: {
            kind: result.draft.type, productId: result.draft.product_id, date: result.draft.transaction_date,
            unit: result.draft.unit, quantity: result.draft.quantity, price: result.draft.unit_price,
            fee: result.draft.fee, questions: [],
          },
        }) : undefined)
      }
      setTurns(previous => [...previous, { role: 'assistant', text: result.reply }])
      if (result.ai_online === false && !result.accepted) setRetry(message)
    } catch (failure) {
      if (controller.signal.aborted) {
        setTurns(previous => [...previous, { role: 'assistant', text: 'Đã dừng phản hồi.' }])
      } else {
        reportError(failure)
      }
      setRetry(message)
    } finally {
      if (replyAbort.current === controller) replyAbort.current = undefined
      setPhase(undefined)
      setPending(false)
    }
  }

  function reportError(failure: unknown) {
    if (!mounted.current) return
    if (failure instanceof ApiError && failure.status === 401) onExpired()
    else setError(errorMessage(failure))
  }

  async function preview(body?: object) {
    if (pending || busy || input.trim()) return
    setPending(true)
    setError('')
    try {
      setReview(await api<{ token: string; review: string }>('/trade-assistant/preview', {
        session: true, accountId, method: 'POST',
        body: { operation: target?.operation ?? 'create', expected: target?.value, draft: body },
      }))
    } catch (failure) {
      reportError(failure)
    } finally {
      setPending(false)
    }
  }

  async function confirm() {
    if (!review || pending || busy || input.trim()) return
    setPending(true)
    setError('')
    try {
      await api('/trade-assistant/confirm', {
        session: true, accountId, method: 'POST', body: { token: review.token },
      })
      const text = target?.operation === 'delete' ? 'Đã hủy giao dịch.'
        : target?.operation === 'update' ? 'Đã cập nhật giao dịch.' : 'Đã lưu giao dịch.'
      setTurns(previous => [...previous, { role: 'assistant', text }])
      startOver()
      onChanged()
    } catch (failure) {
      reportError(failure)
    } finally {
      setPending(false)
    }
  }

  function startOver() {
    setNewTrade(undefined)
    setDraft(undefined)
    setTarget(undefined)
    setReview(undefined)
    setMessages([])
    setRetry(undefined)
    setInput('')
    setError('')
  }

  function newConversation() {
    startOver()
    setSaved(undefined)
    setTurns([])
    setShowHistory(false)
    setRenameChat(undefined)
    setHistoryError('')
  }

  async function withHistory(action: () => Promise<void>) {
    if (!accountId || pending || busy || historyBusy) return
    setHistoryBusy(true)
    setHistoryError('')
    try {
      await action()
    } catch (failure) {
      if (mounted.current) {
        if (failure instanceof ApiError && failure.status === 401) onExpired()
        else setHistoryError(errorMessage(failure))
      }
    } finally {
      setHistoryBusy(false)
    }
  }

  const historyOptions = { session: true, accountId }
  async function openHistory() {
    setShowHistory(true)
    await withHistory(async () => setSavedChats(await api<SavedChat[]>(chatHistoryPath, historyOptions)))
  }

  async function openSaved(id: string) {
    await withHistory(async () => {
      const selected = await api<SavedChatDetail>(chatHistoryPath + '/' + id, historyOptions)
      startOver()
      setSaved(selected)
      setTurns(selected.messages)
      setShowHistory(false)
      setRenameChat(undefined)
    })
  }

  async function renameSaved(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!renameChat?.title.trim()) return
    const { id, title } = renameChat
    await withHistory(async () => {
      const row = await api<SavedChat>(chatHistoryPath + '/' + id, {
        ...historyOptions, method: 'PUT', body: { title },
      })
      setSavedChats(previous => previous.map(item => item.id === id ? row : item))
      if (saved?.id === id) setSaved(row)
      setRenameChat(undefined)
    })
  }

  async function deleteSaved(id?: string) {
    if (!window.confirm(id ? 'Xóa cuộc trò chuyện này?' : 'Xóa toàn bộ lịch sử trò chuyện của bạn?')) return
    await withHistory(async () => {
      await api(chatHistoryPath + (id ? '/' + id : ''), { ...historyOptions, method: 'DELETE' })
      setSavedChats(previous => id ? previous.filter(row => row.id !== id) : [])
      if (!id || saved?.id === id) {
        newConversation()
        setShowHistory(true)
      }
      setRenameChat(undefined)
    })
  }

  const limitReached = provider === 'gemini' && messages.length >= 8
  const actionDisabled = pending || busy || Boolean(input.trim())
  return <div className="trade-chat">
    <header className="assistant-header">
      <span className="assistant-avatar"><Icon name="bot" /></span>
      <div className="assistant-heading"><h2 id="assistant-heading">Trợ lý GoldWise</h2>
        <span role="status" className={aiOnline ? 'assistant-online' : ''}>
          {provider === 'prices' ? 'Giá vàng SJC và dự báo' : aiOnline === false
            ? 'Tra cứu và ghi giao dịch thủ công' : 'Giá vàng, dự báo và tài sản'}
        </span>
      </div>
      <div className="assistant-header-actions">
        <button type="button" title="Cuộc trò chuyện mới" aria-label="Cuộc trò chuyện mới" disabled={busy || pending || historyBusy}
          onClick={newConversation}>＋</button>
        {accountId && <button type="button" title="Lịch sử trò chuyện" aria-label="Lịch sử trò chuyện"
          aria-pressed={showHistory} disabled={busy || pending || historyBusy}
          onClick={() => showHistory ? setShowHistory(false) : void openHistory()}>☰</button>}
        <button type="button" title={expanded ? 'Thu nhỏ kích thước' : 'Mở rộng'} aria-label={expanded ? 'Thu nhỏ kích thước' : 'Mở rộng'} onClick={onExpand}>⛶</button>
        <button type="button" title="Thu gọn" aria-label="Thu gọn" onClick={onMinimize}>−</button>
        <button type="button" title="Đóng chat" aria-label="Đóng chat" disabled={busy || pending} onClick={onCancel}>×</button>
      </div>
    </header>
    {historyError && <p className="error" role="alert">{historyError} {!showHistory && <button type="button"
      className="secondary" onClick={() => { startOver(); setHistoryReload(previous => previous + 1) }}>Thử tải lại</button>}</p>}
    {showHistory ? <section className="assistant-history" aria-label="Lịch sử trò chuyện" aria-busy={historyBusy}>
      <div className="assistant-history-heading"><h3>Lịch sử trò chuyện</h3>
        {savedChats.length > 0 && <button type="button" className="secondary" disabled={historyBusy}
          onClick={() => void deleteSaved()}>Xóa toàn bộ</button>}
      </div>
      <p className="assistant-history-notice">Hội thoại được lưu trong tài khoản. Bạn có thể xóa tại đây.</p>
      {historyBusy && <p role="status">Đang tải lịch sử…</p>}
      {!historyBusy && savedChats.length === 0 && <p>Chưa có cuộc trò chuyện đã lưu.</p>}
      <ul>{savedChats.map(row => <li key={row.id}>
        {renameChat?.id === row.id ? <form onSubmit={event => void renameSaved(event)}>
          <label>Tiêu đề<input value={renameChat.title} maxLength={80}
            onChange={event => setRenameChat({ id: row.id, title: event.target.value })} /></label>
          <div><button type="submit" disabled={historyBusy}>Lưu</button>
            <button type="button" className="secondary" onClick={() => setRenameChat(undefined)}>Hủy</button></div>
        </form> : <>
          <button type="button" className="secondary assistant-history-open" disabled={historyBusy}
            aria-current={saved?.id === row.id ? 'true' : undefined} onClick={() => void openSaved(row.id)}>{row.title}</button>
          <div className="assistant-history-actions">
            <button type="button" className="secondary" disabled={historyBusy} aria-label={'Đổi tên ' + row.title}
              onClick={() => setRenameChat({ id: row.id, title: row.title })}>Đổi tên</button>
            <button type="button" className="secondary" disabled={historyBusy} aria-label={'Xóa ' + row.title}
              onClick={() => void deleteSaved(row.id)}>Xóa</button>
          </div>
        </>}
      </li>)}</ul>
    </section> : provider === undefined || historyBusy ? <p className="loading-state" role="status">Đang mở trợ lý…</p> : <>
        <ol ref={conversation} className="chat-turns" tabIndex={0} aria-label="Cuộc trò chuyện" aria-live="polite">
          <li className="assistant"><strong>Trợ lý GoldWise</strong> {provider === 'gemini'
            ? 'Bạn đã mua hay bán vàng? Hãy kể về một giao dịch bạn muốn ghi.'
            : provider === 'prices' ? 'Hỏi giá vàng SJC TP.HCM, biến động gần đây hoặc dự báo đến ngày mốt.'
              : 'Tra giá vàng SJC, xem biến động và dự báo, hỏi về tài sản hoặc ghi giao dịch.'}</li>
          {turns.map((turn, index) => <li key={index} className={turn.role}>
            <strong>{turn.role === 'user' ? 'Bạn' : 'GoldWise'}</strong>
            {turn.role === 'user' ? turn.text : <AssistantMessage text={turn.text} />}
          </li>)}
          {phase && <li className="assistant assistant-thinking"><span role="status">
            {{analysis: 'Đang phân tích câu hỏi', inference: 'Đang suy luận', receiving: 'Đang nhận kết quả AI',
              lookup: 'Đang tra cứu dữ liệu', validation: 'Đang kiểm tra bản nháp'}[phase] ?? 'Đang xử lý'}
            <span className="assistant-dots" aria-hidden="true"><i /><i /><i /></span>
          </span></li>}
        </ol>
        {turns.length === 0 && !pending && !newTrade && <div className="assistant-suggestions">
          {(provider === 'prices' ? ['Giá vàng SJC hiện tại bao nhiêu?', 'Dự báo giá vàng hôm nay và ngày mai thế nào?']
            : ['Tôi đang giữ bao nhiêu vàng?', 'Dự báo giá vàng hôm nay và ngày mai thế nào?']).map(prompt =>
            <button type="button" className="secondary" key={prompt} onClick={() => { setInput(prompt); composer.current?.focus() }}>{prompt}</button>)}
        </div>}
        <p className="assistant-privacy">Không nhập mật khẩu hoặc thông tin cá nhân.</p>
        <form className="assistant-composer" onSubmit={event => void send(event)}>
          <label aria-label="Tin nhắn"><textarea ref={composer} aria-label="Tin nhắn" onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              if (!pending) event.currentTarget.form?.requestSubmit()
            }
          }} placeholder="Nhập câu hỏi…" value={input} onChange={event => setInput(event.target.value)}
            rows={1} maxLength={300} required readOnly={pending} disabled={busy || limitReached} /></label>
          {phase ? <button type="button" className="assistant-send" aria-label="Dừng phản hồi" title="Dừng phản hồi"
            onClick={() => replyAbort.current?.abort()}>■</button>
            : <button type="submit" className="assistant-send" aria-label="Gửi tin nhắn" title="Gửi tin nhắn"
              disabled={pending || busy || !input.trim() || limitReached}>↑</button>}
        </form>
        {limitReached && <p>Cuộc trò chuyện đã đủ 8 lượt. Bạn có thể kiểm tra bản nháp hiện có hoặc bắt đầu lại.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {retry && <button type="button" className="secondary" disabled={pending || busy || Boolean(input.trim())}
          onClick={() => void ask(retry, true)}>Thử lại tin nhắn</button>}
        {(provider === 'portfolio' || provider === 'groq') && !newTrade && !target && !review && <details className="assistant-trade-actions">
          <summary>Ghi giao dịch thủ công</summary>
          <div className="actions">
          <button type="button" className="secondary" disabled={actionDisabled} onClick={() => setNewTrade('BUY')}>Tạo bản nháp mua</button>
          <button type="button" className="secondary" disabled={actionDisabled} onClick={() => setNewTrade('SELL')}>Tạo bản nháp bán</button>
          </div>
        </details>}
        {(draft || target || newTrade || review) && <div className="sentence-draft">
          {input.trim() && <p>Gửi tin nhắn đang nhập hoặc xóa nội dung ô chat trước khi xác nhận.</p>}
          <div hidden={Boolean(review)}>
            {newTrade && <>
              <h4>{newTrade === 'BUY' ? 'Ghi mua vàng' : 'Ghi bán vàng'}</h4>
              <TradeForm products={products} editing={null} initialTrade={newTrade} reviewOnly
                busy={busy} confirmDisabled={actionDisabled} onSave={body => void preview(body)}
                onCancel={() => { setNewTrade(undefined); setError('') }} />
            </>}
            {draft && <>
              <h4>Bản nháp giao dịch</h4>
              <TradeForm key={draft.revision} products={products} editing={null} sentenceDraft={draft.value}
                busy={busy} confirmDisabled={actionDisabled} reviewOnly={provider !== 'gemini'}
                onSave={provider !== 'gemini' ? body => void preview(body) : onSave}
                onCancel={() => { setDraft(undefined); setError('') }} />
            </>}
            {target?.operation === 'update' && <>
              <h4>Sửa giao dịch #{target.value.id}</h4>
              <TradeForm key={target.value.id} products={products} editing={target.value} reviewOnly
                busy={busy} confirmDisabled={actionDisabled} onSave={body => void preview(body)} />
            </>}
            {target?.operation === 'delete' && <button type="button" disabled={actionDisabled}
              onClick={() => void preview()}>Xem lại giao dịch #{target.value.id} cần hủy</button>}
          </div>
          {review && <>
            <h4>Xác nhận thay đổi</h4>
            <p className="chat-review">{review.review}</p>
            <div className="actions">
              <button type="button" disabled={actionDisabled} onClick={() => void confirm()}>
                {target?.operation === 'delete' ? 'Xác nhận hủy giao dịch'
                  : target?.operation === 'update' ? 'Xác nhận lưu chỉnh sửa' : 'Xác nhận lưu giao dịch'}
              </button>
              <button type="button" className="secondary" disabled={pending || busy}
                onClick={() => { setReview(undefined); setError('') }}>Quay lại</button>
            </div>
          </>}
        </div>}
      </>}

  </div>
}

const pageSize = 25
const defaultFilters = { product_id: '', type: '', date_from: '', date_to: '' }

function QuickPortfolio({ overviewRevision, onAccount, onExpired }: {
  overviewRevision: number; onAccount: () => void; onExpired: () => void
}) {
  const [summary, setSummary] = useState<{ user: User; products: Product[]; portfolio: Portfolio }>()
  const [draft, setDraft] = useState<TradeType | 'sentence'>()
  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [saveError, setSaveError] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const options = { session: true, signal: controller.signal }
    setLoading(true)
    setLoadError('')
    void Promise.all([
      api<User>('/auth/me', options),
      api<Product[]>('/market/products', { signal: controller.signal }),
      api<Portfolio>('/portfolio', options),
    ]).then(([user, products, portfolio]) => {
      if (!controller.signal.aborted) setSummary({ user, products, portfolio })
    }).catch(error => {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) onExpired()
      else setLoadError(errorMessage(error))
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [onExpired, overviewRevision, revision])

  function refresh() {
    setLoading(true)
    setLoadError('')
    setRevision(value => value + 1)
  }

  async function save(body: object) {
    if (!summary || busy) return
    setBusy(true)
    setSaveError('')
    try {
      await api('/transactions', { session: true, accountId: summary.user.id, method: 'POST', body })
      setDraft(undefined)
      setSaved(true)
      refresh()
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onExpired()
      else setSaveError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  const portfolio = summary?.portfolio
  const quantity = portfolio?.holdings.reduce((total, holding) => total + Number(holding.quantity_gram), 0)
  return <section className="card quick-portfolio" aria-labelledby="quick-portfolio-title">
    <header className="workspace-title">
      <h2 id="quick-portfolio-title" className="section-with-icon"><span className="icon-tile"><Icon name="wallet" /></span>Tài sản của tôi</h2>
      <button type="button" className="secondary" disabled={busy} onClick={onAccount}>Xem chi tiết</button>
    </header>
    {saved && <p role="status">Đã lưu giao dịch.</p>}
    {loading && <p className="loading-state" role="status">Đang tải tài sản…</p>}
    {loadError && <p className="notice" role="alert">{loadError} <button type="button" className="secondary" onClick={refresh}>Thử lại</button></p>}
    {!loading && !loadError && portfolio && <>
      <div className="metrics quick-metrics">
        <div className="metric-hero"><span>Tổng giá trị tài sản</span><strong>{money(portfolio.market_value)}</strong></div>
        <div className="metric-profit"><span>Tổng lãi/lỗ</span><ProfitValue value={portfolio.total_pl} /></div>
        <div><span>Đang nắm giữ</span><strong>{goldWeight(quantity ?? 0)}</strong></div>
        <div><span>Giá vốn còn lại</span><strong>{money(portfolio.cost)}</strong></div>
      </div>
      {portfolio.holdings.length === 0 && <p>Chưa có vàng đang nắm giữ.</p>}
      {portfolio.holdings.length > 0 && portfolio.market_value === null && <p>Chờ báo giá mua vào đủ mới để định giá.</p>}
    </>}
    {!draft && <div className="actions quick-actions">
      <button type="button" disabled={loading || !summary?.products.length} onClick={() => { setSaved(false); setDraft('BUY') }}>Ghi mua</button>
      <button type="button" className="secondary" disabled={loading || !summary?.products.length} onClick={() => { setSaved(false); setDraft('SELL') }}>Ghi bán</button>
      <button type="button" className="secondary" disabled={loading || !summary?.products.length} onClick={() => { setSaved(false); setDraft('sentence') }}>Ghi bằng câu</button>
    </div>}
    {draft && summary && <section className="quick-trade" aria-labelledby="quick-trade-title">
      <h3 id="quick-trade-title">Ghi giao dịch</h3>
      {draft === 'sentence' ? <TradeSentence products={summary.products} busy={busy}
        onSave={body => void save(body)} onCancel={() => { setDraft(undefined); setSaveError('') }} />
        : <TradeForm editing={null} products={summary.products} initialTrade={draft} busy={busy}
          onSave={body => void save(body)} onCancel={() => { setDraft(undefined); setSaveError('') }} />}
      {saveError && <p role="alert" className="error">{saveError}</p>}
    </section>}
  </section>
}

function FloatingAssistant({ user, available, onChanged, onExpired }: {
  user: User | null; available: boolean; onChanged: () => void; onExpired: () => void
}) {
  const signedIn = user !== null
  const [visibility, setVisibility] = useState<'closed' | 'open' | 'minimized'>('closed')
  const open = available && visibility === 'open'
  const [expanded, setExpanded] = useState(false)
  const [data, setData] = useState<{ user: User; products: Product[] }>()
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [saving, setSaving] = useState(false)
  const launcher = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)
  const widget = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!open) return
    panel.current?.focus({ preventScroll: true })
    function minimizeOutside(event: Event) {
      if (event.target instanceof Node && !widget.current?.contains(event.target)) {
        setVisibility('minimized')
      }
    }
    document.addEventListener('pointerdown', minimizeOutside)
    document.addEventListener('focusin', minimizeOutside)
    return () => {
      document.removeEventListener('pointerdown', minimizeOutside)
      document.removeEventListener('focusin', minimizeOutside)
    }
  }, [open])

  useEffect(() => {
    if (!user || !open || data) return
    const controller = new AbortController()
    const { signal } = controller
    void api<Product[]>('/market/products', { signal }).then(products => {
      if (!signal.aborted) setData({ user, products })
    }).catch(failure => {
      if (signal.aborted) return
      if (failure instanceof ApiError && failure.status === 401) onExpired()
      else setError(errorMessage(failure))
    })
    return () => controller.abort()
  }, [user, open, attempt, data, onExpired])

  function close() {
    setVisibility('closed')
    setError('')
    launcher.current?.focus()
  }

  async function save(body: object) {
    if (!data || saving) return
    setSaving(true)
    setError('')
    try {
      await api('/transactions', { session: true, accountId: data.user.id, method: 'POST', body })
      onChanged()
      close()
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onExpired()
      else setError(errorMessage(failure))
    } finally {
      setSaving(false)
    }
  }

  return <aside ref={widget} className="assistant-widget" hidden={!available}>
    <section id="assistant-panel" ref={panel} tabIndex={-1} hidden={!open}
      className={expanded ? 'card assistant-panel assistant-expanded' : 'card assistant-panel'} role="dialog" aria-labelledby="assistant-heading"
      onKeyDown={event => { if (event.key === 'Escape') { setVisibility('minimized'); launcher.current?.focus() } }}>
      {signedIn && !data && <h2 id="assistant-heading">Trợ lý GoldWise</h2>}
      {error && <p className="error" role="alert">{error} {!data && <button type="button" className="secondary"
        onClick={() => { setError(''); setAttempt(value => value + 1) }}>Thử lại</button>}</p>}
      {(!signedIn || data) ? <TradeChat accountId={data?.user.id} products={data?.products ?? []} busy={saving} onSave={body => void save(body)}
        expanded={expanded} onExpand={() => setExpanded(value => !value)}
        onMinimize={() => { setVisibility('minimized'); launcher.current?.focus() }}
        onChanged={onChanged} onExpired={onExpired} onCancel={close} />
        : !error && <p className="loading-state" role="status">Đang mở trợ lý…</p>}
    </section>
    <button ref={launcher} type="button" className="assistant-launcher" title={open ? 'Thu gọn trợ lý' : 'Trợ lý GoldWise'}
      aria-label={open ? 'Thu gọn trợ lý' : 'Mở Trợ lý GoldWise AI'} aria-expanded={open} aria-controls={open ? 'assistant-panel' : undefined}
      onClick={() => setVisibility(open ? 'minimized' : 'open')}>
      {open ? <span aria-hidden="true">×</span> : <><Icon name="bot" /><span className="assistant-launcher-label">GoldWise AI</span></>}
    </button>
  </aside>
}

function AccountMenu({ user, onEnd, transactionBusy }: { user: User; onEnd: () => void; transactionBusy: boolean }) {
  const menu = useRef<HTMLDetailsElement>(null)
  const toggle = useRef<HTMLElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function logout() {
    setBusy(true)
    setError('')
    try {
      await api('/auth/logout', { method: 'POST', session: true })
      onEnd()
    } catch (failure) {
      setError(errorMessage(failure))
      setBusy(false)
    }
  }

  return <details ref={menu} className="account-menu" onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
  }} onKeyDown={event => {
    if (event.key === 'Escape' && menu.current?.open) {
      menu.current.open = false
      toggle.current?.focus()
    }
  }}>
    <summary ref={toggle} aria-label="Menu tài khoản" title="Tài khoản"><Icon name="user" /></summary>
    <div className="account-menu-panel">
      <strong>{user.full_name}</strong>
      <p>{user.email}</p>
      <button type="button" className="secondary" disabled={busy || transactionBusy} onClick={() => void logout()}>
        {busy ? 'Đang đăng xuất…' : 'Đăng xuất'}
      </button>
      {error && <p className="error" role="alert">Chưa đăng xuất được. {error}</p>}
    </div>
  </details>
}

function Dashboard({ user, onEnd, showTrades, assistantRevision, onTradeBusy }: {
  user: User; onEnd: (expired?: boolean) => void; showTrades: boolean; assistantRevision: number
  onTradeBusy: (busy: boolean) => void
}) {
  const [products, setProducts] = useState<Product[]>([])
  const [portfolio, setPortfolio] = useState<Portfolio>()
  const [trades, setTrades] = useState<Trade[]>([])
  const [editing, setEditing] = useState<Trade | null>(null)
  const [sentenceMode, setSentenceMode] = useState(false)
  const [formRevision, setFormRevision] = useState(0)
  const [filters, setFilters] = useState(defaultFilters)
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')
  const productName = (id: string) => products.find(product => product.id === id)?.name ?? 'Sản phẩm vàng'

  useEffect(() => {
    const controller = new AbortController()
    const query = new URLSearchParams({ limit: String(pageSize), offset: String(offset) })
    Object.entries(filters).forEach(([key, value]) => { if (value) query.set(key, value) })
    setLoading(true)
    setLoadError('')
    const options = { session: true, signal: controller.signal }
    void Promise.all([
      api<Product[]>('/market/products', options),
      api<Portfolio>('/portfolio', options), api<Trade[]>('/transactions?' + query, options),
    ]).then(([nextProducts, nextPortfolio, nextTrades]) => {
      if (controller.signal.aborted) return
      setProducts(nextProducts)
      setPortfolio(nextPortfolio)
      setTrades(nextTrades)
    }).catch(error => {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) onEnd(true)
      else setLoadError(errorMessage(error))
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [filters, offset, revision, assistantRevision, onEnd, user.id])

  async function changeTrade(method: 'POST' | 'PUT' | 'DELETE', body?: object, id?: number) {
    setBusy(true)
    onTradeBusy(true)
    setActionError('')
    setNotice('')
    try {
      await api(id === undefined ? '/transactions' : '/transactions/' + id, { session: true, accountId: user.id, method, body })
      setEditing(null)
      if (method === 'POST') setSentenceMode(false)
      setFormRevision(value => value + 1)
      setOffset(0)
      setRevision(value => value + 1)
      setNotice(method === 'DELETE' ? 'Đã xóa giao dịch.' : 'Đã lưu giao dịch.')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onEnd(true)
      else setActionError(errorMessage(error))
    } finally {
      setBusy(false)
      onTradeBusy(false)
    }
  }

  const totalWeight = portfolio?.holdings.reduce((sum, holding) => sum + Number(holding.quantity_gram), 0) ?? 0
  const unrealizedRate = portfolio?.unrealized_pl != null
    ? displayPercent(Number(portfolio.unrealized_pl), Number(portfolio.cost)) : null

  return <>
    <header className="workspace-title">
      <div><h1>{showTrades ? 'Giao dịch' : 'Tài sản của tôi'}</h1><p>{user.full_name}</p></div>
    </header>
    {loadError && <div className="notice" role="alert">{loadError} <button className="secondary" onClick={() => setRevision(value => value + 1)}>Thử lại</button></div>}
    {loading && <p className="loading-state" role="status">Đang tải dữ liệu…</p>}
    {!showTrades && portfolio && <section className="card portfolio-card" aria-label="Danh mục tài sản">
      <div className="metrics portfolio-summary">
        <div className="metric-hero"><span>Tổng giá trị tài sản</span><strong>{money(portfolio.market_value)}</strong></div>
        <div className="metric-profit"><span>Lãi/lỗ chưa thực hiện</span><ProfitValue value={portfolio.unrealized_pl} /></div>
        <div className="metric-weight"><span>Đang nắm giữ</span><strong>{goldWeight(totalWeight)}</strong></div>
        <div><span>Giá vốn còn lại</span><strong>{money(portfolio.cost)}</strong></div>
      </div>
      <div className="metrics portfolio-breakdown">
        <div><span>Lãi/lỗ đã thực hiện</span><ProfitValue value={portfolio.realized_pl} /></div>
        <div><span>Tổng lãi/lỗ</span><ProfitValue value={portfolio.total_pl} /></div>
        {unrealizedRate !== null && <div><span>Tỷ suất chưa thực hiện trên giá vốn còn lại</span><strong>{unrealizedRate}</strong></div>}
      </div>
      {portfolio.holdings.length > 0 && <p>Định giá theo giá SJC mua vào tại khu vực của sản phẩm.</p>}
      {portfolio.holdings.length > 1 && <PortfolioAllocation holdings={portfolio.holdings} products={products} />}
      <h2 className="holdings-title">Danh mục nắm giữ</h2>
      {portfolio.holdings.length ? <ul className="holdings">
        {portfolio.holdings.map(holding => <li key={holding.product_id}>
          <h3>{productName(holding.product_id)}</h3>
          <dl>
            <div><dt>Khối lượng</dt><dd>{goldWeight(holding.quantity_gram)}</dd></div>
            <div><dt>Giá vốn bình quân</dt><dd>{money(Number(holding.average_cost_per_gram) * gramsPerChi)}/chỉ<br />{money(holding.average_cost_per_gram)}/g</dd></div>
            <div><dt>Giá trị thị trường</dt><dd>{holding.market_status === 'stale' ? 'Báo giá đã cũ' : money(holding.market_value)}</dd></div>
          </dl>
          {holding.quote_observed_at && <p>Báo giá lúc {vietnamTimestamp(holding.quote_observed_at)}</p>}
        </li>)}
      </ul> : <p>Chưa có vàng đang nắm giữ.</p>}
    </section>}
    {!showTrades && <ForecastImpact revision={revision + assistantRevision} />}
    {showTrades && <section className="card" id="trade-form">
      <h2>{editing ? 'Sửa giao dịch' : 'Thêm giao dịch'}</h2>
      {!products.length && <p>Danh mục sản phẩm đang trống.</p>}
      {!editing && !sentenceMode && <div className="actions"><button type="button" className="secondary" disabled={busy || !products.length}
        onClick={() => { setSentenceMode(true); setActionError(''); setNotice('') }}>Ghi bằng câu</button></div>}
      {sentenceMode && !editing ? <TradeSentence products={products} busy={busy} onSave={body => void changeTrade('POST', body)}
        onCancel={() => { setSentenceMode(false); setActionError('') }} />
      : <TradeForm key={editing?.id ?? 'new-' + formRevision} products={products} editing={editing} busy={busy}
        onCancel={editing ? () => { setEditing(null); setActionError('') } : undefined}
        onSave={body => void changeTrade(editing ? 'PUT' : 'POST', body, editing?.id)} />}
      {actionError && <p className="error" role="alert">{actionError}</p>}
      {notice && <p role="status">{notice}</p>}
    </section>}
    {showTrades && <section className="card">
      <h2>Lịch sử giao dịch</h2>
      <form className="filters" onSubmit={event => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        setOffset(0)
        setFilters({
          product_id: String(data.get('product_id') ?? ''), type: String(data.get('type') ?? ''),
          date_from: String(data.get('date_from') ?? ''), date_to: String(data.get('date_to') ?? ''),
        })
      }}>
        <label>Sản phẩm<select name="product_id"><option value="">Tất cả</option>{products.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Loại<select name="type"><option value="">Tất cả</option><option value="BUY">Mua</option><option value="SELL">Bán</option></select></label>
        <label>Từ ngày<input name="date_from" type="date" /></label>
        <label>Đến ngày<input name="date_to" type="date" /></label>
        <button type="submit" className="secondary">Lọc</button>
      </form>
      {!trades.length && !loading ? <p>Chưa có giao dịch trong danh sách.</p> : <div className="table-scroll" role="region" tabIndex={0} aria-label="Bảng giao dịch, có thể cuộn ngang">
        <table className="transactions-table"><thead><tr><th>Ngày</th><th>Loại</th><th>Sản phẩm</th><th>Khối lượng</th><th>Đơn giá (₫/g)</th><th>Thành tiền trước phí</th><th>Phí</th><th>Thao tác</th></tr></thead>
          <tbody>{trades.map(trade => <tr key={trade.id}>
            <td>{formatDate(trade.transaction_date)}</td>
            <td><span className={trade.type === 'BUY' ? 'trade-label trade-buy' : 'trade-label trade-sell'}>
              <span aria-hidden="true">{trade.type === 'BUY' ? '↓' : '↑'}</span> {trade.type === 'BUY' ? 'Mua' : 'Bán'}
            </span></td><td>{productName(trade.product_id)}</td>
            <td className="numeric">{quantityFormat.format(trade.quantity_gram)} g</td><td className="numeric">{money(trade.unit_price)}</td>
            <td className="numeric"><strong>{money(Number(trade.quantity_gram) * Number(trade.unit_price))}</strong></td>
            <td className="numeric">{money(trade.fee)}</td>
            <td className="actions">
              <button type="button" className="secondary" disabled={busy} onClick={() => {
                setEditing(trade)
                setSentenceMode(false)
                setActionError('')
                document.getElementById('trade-form')?.scrollIntoView({ block: 'start' })
              }}>Sửa</button>
              <button type="button" className="secondary" disabled={busy} onClick={() => {
                if (window.confirm('Xóa giao dịch này?')) void changeTrade('DELETE', undefined, trade.id)
              }}>Xóa</button>
            </td>
          </tr>)}</tbody>
        </table>
      </div>}
      {(offset > 0 || trades.length === pageSize) && <div className="actions pagination">
        <button type="button" className="secondary" disabled={offset === 0 || loading} onClick={() => setOffset(offset - pageSize)}>Trang trước</button>
        <button type="button" className="secondary" disabled={trades.length < pageSize || loading} onClick={() => setOffset(offset + pageSize)}>Trang sau</button>
      </div>}
    </section>}
  </>
}

function App() {
  const [session, setSession] = useState<User | 'checking' | 'signed-out' | 'expired' | 'unavailable'>('checking')
  const [sessionCheck, setSessionCheck] = useState(0)
  const [assistantRevision, setAssistantRevision] = useState(0)
  const [transactionBusy, setTransactionBusy] = useState(false)
  const [page, setPage] = useState<'overview' | 'account' | 'trades' | 'market' | 'forecast' | 'evaluation'>('overview')
  const user = typeof session === 'object' ? session : null
  const signedIn = user !== null
  const privatePage = page === 'account' || page === 'trades'
  const signingIn = privatePage && !signedIn

  useEffect(() => {
    function refreshSession(event: StorageEvent) {
      if (event.key !== sessionChangeKey) return
      setSession('checking')
      setSessionCheck(value => value + 1)
    }
    window.addEventListener('storage', refreshSession)
    return () => window.removeEventListener('storage', refreshSession)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    void api<User>('/auth/me', { session: true, signal })
      .then(profile => { if (!signal.aborted) setSession(profile) })
      .catch(error => {
        if (!signal.aborted) setSession(error instanceof ApiError && error.status === 401 ? 'signed-out' : 'unavailable')
      })
    return () => controller.abort()
  }, [sessionCheck])

  const end = useCallback((expired = false) => {
    setSession(expired ? 'expired' : 'signed-out')
    if (!expired) {
      signalSessionChange()
      setPage('account')
    }
  }, [])
  const openAccount = useCallback(() => setPage('account'), [])
  const overviewExpired = useCallback(() => {
    end(true)
    openAccount()
  }, [end, openAccount])
  useEffect(() => { window.scrollTo(0, 0) }, [page])
  return <>
    <header className="brand"><div>
      <span className="brand-mark"><span className="brand-symbol"><Icon name="gold" /></span>GoldWise</span>
      {signingIn ? <button type="button" className="account-link" onClick={() => setPage('overview')}>Về Tổng quan</button>
      : <nav aria-label="Điều hướng chính">
        <button type="button" aria-pressed={page === 'overview'} onClick={() => setPage('overview')}>Tổng quan</button>
        <button type="button" aria-pressed={page === 'market'} onClick={() => setPage('market')}>Thị trường</button>
        <button type="button" aria-pressed={page === 'forecast'} onClick={() => setPage('forecast')}>Dự báo</button>
        <button type="button" aria-pressed={page === 'evaluation'} onClick={() => setPage('evaluation')}>Đánh giá</button>
        <button type="button" aria-pressed={page === 'account'} onClick={() => setPage('account')}>
          {signedIn ? 'Tài sản' : 'Tài khoản'}
        </button>
        {signedIn && <button type="button" aria-pressed={page === 'trades'} onClick={() => setPage('trades')}>Giao dịch</button>}
      </nav>}
      <div className="brand-tools">
        <ThemePicker />
        {user && <AccountMenu user={user} onEnd={end} transactionBusy={transactionBusy} />}
      </div>
    </div></header>
    <main className={signingIn ? 'account-main' : undefined}>
      {session === 'expired' && privatePage && <p className="notice" role="status">Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.</p>}
      {page === 'overview' && <Overview accountPanel={signedIn ? revision => (
        <QuickPortfolio overviewRevision={revision + assistantRevision} onAccount={openAccount} onExpired={overviewExpired} />
      ) : undefined}
        onMarket={() => setPage('market')} onForecast={() => setPage('forecast')} onAccount={openAccount} />}
      {page === 'market' && <Market />}
      {page === 'forecast' && <ForecastPage />}
      {page === 'evaluation' && <EvaluationPage />}
      {privatePage && (user ? <Dashboard user={user} onEnd={end} showTrades={page === 'trades'} assistantRevision={assistantRevision} onTradeBusy={setTransactionBusy} />
        : session === 'checking' ? <p className="loading-state" role="status">Đang kiểm tra phiên đăng nhập…</p>
        : session === 'unavailable' ? <section className="card">
          <p role="alert">Chưa kiểm tra được phiên đăng nhập.</p>
          <button type="button" onClick={() => { setSession('checking'); setSessionCheck(value => value + 1) }}>Thử lại</button>
        </section>
        : <AccountForm onLogin={() => { signalSessionChange(); setSession('checking'); setSessionCheck(value => value + 1) }} />)}
    </main>
    <FloatingAssistant key={user?.id ?? 'guest'} user={user} available={!signingIn && session !== 'checking'}
      onExpired={overviewExpired} onChanged={() => setAssistantRevision(value => value + 1)} />
  </>
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
