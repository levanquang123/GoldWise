import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage, type DecimalValue, type Product } from './api'
import { IGoldAttribution } from './IGoldAttribution'

type QuoteStatus = 'current' | 'stale' | 'unavailable'
type Source<T> = { status: QuoteStatus; quote: T | null }
type Quote = { source: string; business_date: string; observed_at: string | null; available_at: string }
type DomesticQuote = Quote & { buy_price: DecimalValue; sell_price: DecimalValue }
type ExternalQuote = Quote & { value: DecimalValue }
export type MarketSnapshot = {
  domestic: Source<DomesticQuote>; spot: Source<ExternalQuote>; fx: Source<ExternalQuote>
  world_vnd_per_luong: DecimalValue | null
}

const MarketHistoryChart = lazy(() => import('./MarketHistoryChart'))
const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const localTime = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short' })
const day = (value: string) => value.split('-').reverse().join('/')
const sourceLabels: Record<string, string> = {
  'sjc.com.vn': 'SJC', 'igoldvn.com': 'iGold', 'gold-api.com': 'Gold API', 'frankfurter.dev': 'Frankfurter',
}

function QuoteCard({ title, status, quote, children }: {
  title: string; status: QuoteStatus; quote: Quote | null; children: React.ReactNode
}) {
  return <article>
    <h3>{title}</h3>
    {quote ? <>
      {children}
      <p className="quote-source">
        {sourceLabels[quote.source] ?? quote.source} · {quote.observed_at ? localTime.format(new Date(quote.observed_at)) : day(quote.business_date)}
      </p>
      {status === 'stale' && <p className="quote-stale">Dữ liệu cũ</p>}
    </> : <p>Chưa có dữ liệu.</p>}
  </article>
}

export function MarketQuotes({ snapshot }: { snapshot: MarketSnapshot }) {
  return <section className="card market" aria-label="Báo giá mới nhất">
    <QuoteCard title="Vàng miếng SJC" {...snapshot.domestic}>
      {snapshot.domestic.quote && <>
        <strong>{number.format(snapshot.domestic.quote.buy_price)} ₫/lượng</strong><span>Cửa hàng mua vào</span>
        <strong>{number.format(snapshot.domestic.quote.sell_price)} ₫/lượng</strong><span>Cửa hàng bán ra</span>
        <p>Bạn mua vàng thì xem giá bán ra. Bạn bán vàng thì xem giá mua vào.</p>
      </>}
    </QuoteCard>
    <QuoteCard title="Vàng thế giới" {...snapshot.spot}>
      {snapshot.spot.quote && <strong>{number.format(snapshot.spot.quote.value)} USD/oz troy</strong>}
    </QuoteCard>
    <QuoteCard title="Tỷ giá tham chiếu" {...snapshot.fx}>
      {snapshot.fx.quote && <strong>{number.format(snapshot.fx.quote.value)} VND/USD</strong>}
    </QuoteCard>
    <aside>
      <h3>Vàng thế giới quy đổi</h3>
      {snapshot.world_vnd_per_luong === null ? <p>Chưa đủ dữ liệu mới để quy đổi.</p>
        : <strong>{number.format(snapshot.world_vnd_per_luong)} ₫/lượng</strong>}
      <p>Quy đổi từ giá vàng thế giới và tỷ giá tham chiếu.</p>
    </aside>
  </section>
}

export function Market() {
  const [product, setProduct] = useState<Product>()
  const [snapshot, setSnapshot] = useState<MarketSnapshot>()
  const [history, setHistory] = useState<DomesticQuote[]>([])
  const [historyQuery, setHistoryQuery] = useState('')
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    async function load() {
      setLoading(true)
      setError('')
      try {
        const products = await api<Product[]>('/market/products', { signal })
        const selected = products[0]
        if (signal.aborted) return
        if (!selected) {
          setProduct(undefined)
          return
        }
        const query = new URLSearchParams(historyQuery)
        query.set('product_id', selected.id)
        const [nextSnapshot, nextHistory] = await Promise.all([
          api<MarketSnapshot>('/market/latest?' + new URLSearchParams({ product_id: selected.id }), { signal }),
          api<DomesticQuote[]>('/market/history?' + query, { signal }),
        ])
        if (signal.aborted) return
        setProduct(selected)
        setSnapshot(nextSnapshot)
        setHistory(nextHistory)
      } catch (error) {
        if (!signal.aborted) setError(errorMessage(error))
      } finally {
        if (!signal.aborted) setLoading(false)
      }
    }
    void load()
    return () => controller.abort()
  }, [historyQuery, revision])

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const query = new URLSearchParams()
    for (const field of ['date_from', 'date_to'] as const) {
      const value = data.get(field)
      if (typeof value === 'string' && value) query.set(field, value)
    }
    setHistoryQuery(query.toString())
  }

  return <>
    <header className="workspace-title">
      <div><h1>Thị trường vàng</h1>{product && <p>{product.name} · {product.region}</p>}</div>
      <button type="button" className="secondary" disabled={loading} onClick={() => setRevision(revision + 1)}>Làm mới</button>
    </header>
    {loading && <p role="status">Đang tải giá thị trường…</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    {!loading && !error && !product && <p>Chưa có sản phẩm trong danh mục.</p>}
    {snapshot && <>
      <MarketQuotes snapshot={snapshot} />
      <section className="card">
        <h2>Lịch sử giá chốt ngày</h2>
        <IGoldAttribution />
        <p>Giá cuối mỗi ngày theo giờ Việt Nam. Hiển thị tối đa 30 ngày có dữ liệu.</p>
        <form className="filters market-filters" onSubmit={filter}>
          <label>Từ ngày<input name="date_from" type="date" /></label>
          <label>Đến ngày<input name="date_to" type="date" /></label>
          <button type="submit" className="secondary" disabled={loading}>Lọc</button>
        </form>
        {!loading && !error && (history.length ? <>
          <Suspense fallback={<p role="status">Đang tải biểu đồ…</p>}>
            <MarketHistoryChart history={history} />
          </Suspense>
          <div className="table-scroll">
            <table><thead><tr><th>Ngày</th><th>Cửa hàng mua vào (₫/lượng)</th><th>Cửa hàng bán ra (₫/lượng)</th></tr></thead>
              <tbody>{history.map(quote => <tr key={quote.business_date}>
                <td>{day(quote.business_date)}</td><td>{number.format(quote.buy_price)}</td><td>{number.format(quote.sell_price)}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </> : <p>Không có giá lịch sử trong khoảng này.</p>)}
      </section>
    </>}
  </>
}
