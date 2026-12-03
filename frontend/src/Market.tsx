import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage, type DecimalValue, type Product } from './api'
import { IGoldAttribution } from './IGoldAttribution'
import { Icon } from './Icon'
import { vietnamDay as day, vietnamTimestamp } from './format'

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
const wholeDong = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 0 })
const sourceLabels: Record<string, string> = {
  'sjc.com.vn': 'SJC', 'igoldvn.com': 'iGold', 'gold-api.com': 'Gold API', 'frankfurter.dev': 'Frankfurter',
}
const quoteSources = { gold: 'SJC', globe: 'Gold API', exchange: 'Frankfurter' }
const freshnessLabels: Record<QuoteStatus, string> = {
  current: 'Trong ngưỡng cập nhật', stale: 'Dữ liệu đã cũ', unavailable: 'Chưa có dữ liệu dùng được',
}

function QuoteCard({ title, icon, status, quote, children }: {
  title: string; icon: 'gold' | 'globe' | 'exchange'; status: QuoteStatus; quote: Quote | null; children: React.ReactNode
}) {
  return <article className={`quote-card quote-${icon}`}>
    <h3 className="section-with-icon"><span className="icon-tile"><Icon name={icon} /></span>{title}</h3>
    {quote && children}
    <div className="quote-source">
      <p>{quote ? sourceLabels[quote.source] ?? quote.source : quoteSources[icon]}
        {' · '}<span className={status === 'stale' ? 'quote-stale' : undefined}>{freshnessLabels[status]}</span></p>
      {quote && <>
        <p>{quote.observed_at ? `Báo giá lúc ${vietnamTimestamp(quote.observed_at)}` : `Ngày dữ liệu ${day(quote.business_date)}`}</p>
        <p>GoldWise nhận lúc {vietnamTimestamp(quote.available_at)} (giờ VN)</p>
      </>}
    </div>
  </article>
}

function QuoteValue({ value, unit, format = number }: { value: DecimalValue; unit: string; format?: Intl.NumberFormat }) {
  return <div className="quote-value"><strong>{format.format(value)}</strong><span>{unit}</span></div>
}

export function MarketQuotes({ snapshot }: { snapshot: MarketSnapshot }) {
  return <section className="market" aria-label="Báo giá mới nhất">
    <QuoteCard title="Vàng miếng SJC" icon="gold" {...snapshot.domestic}>
      {snapshot.domestic.quote && <>
        <div className="quote-sides">
          <div><p>Cửa hàng mua vào</p><QuoteValue value={snapshot.domestic.quote.buy_price} unit="₫/lượng" /></div>
          <div><p>Cửa hàng bán ra</p><QuoteValue value={snapshot.domestic.quote.sell_price} unit="₫/lượng" /></div>
        </div>
        <p className="quote-guidance">Bạn bán vàng → xem giá mua vào. Bạn mua vàng → xem giá bán ra.</p>
      </>}
    </QuoteCard>
    <QuoteCard title="Vàng thế giới" icon="globe" {...snapshot.spot}>
      {snapshot.spot.quote && <QuoteValue value={snapshot.spot.quote.value} unit="USD/oz troy" />}
    </QuoteCard>
    <QuoteCard title="Tỷ giá tham chiếu" icon="exchange" {...snapshot.fx}>
      {snapshot.fx.quote && <QuoteValue value={snapshot.fx.quote.value} unit="VND/USD" />}
    </QuoteCard>
    <aside className="quote-card quote-equivalent">
      <h3 className="section-with-icon"><span className="icon-tile"><Icon name="chart" /></span>Vàng thế giới quy đổi</h3>
      {snapshot.world_vnd_per_luong === null ? <p>Chưa đủ dữ liệu mới để quy đổi.</p>
        : <QuoteValue value={snapshot.world_vnd_per_luong} unit="₫/lượng" format={wholeDong} />}
      <p>Quy đổi từ các mốc Gold API và Frankfurter hiển thị bên cạnh.</p>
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
    {loading && <p className="loading-state" role="status">Đang tải giá thị trường…</p>}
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
          <Suspense fallback={<p className="loading-state" role="status">Đang tải biểu đồ…</p>}>
            <MarketHistoryChart history={history} />
          </Suspense>
          <div className="table-scroll" role="region" tabIndex={0} aria-label="Bảng lịch sử giá chốt, có thể cuộn ngang">
            <table className="market-table"><thead><tr><th>Ngày</th><th>Cửa hàng mua vào (₫/lượng)</th><th>Cửa hàng bán ra (₫/lượng)</th></tr></thead>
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
