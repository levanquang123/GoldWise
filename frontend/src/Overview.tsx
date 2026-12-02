import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { api, errorMessage, type Product } from './api'
import { statusLabels, type ForecastRecord } from './Forecast'
import { IGoldAttribution } from './IGoldAttribution'
import { MarketQuotes, type MarketSnapshot } from './Market'
import type { HistoryQuote } from './MarketHistoryChart'

const MarketHistoryChart = lazy(() => import('./MarketHistoryChart'))
const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const localTime = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short',
})

async function loadMarket(signal: AbortSignal) {
  const [product] = await api<Product[]>('/market/products', { signal })
  if (!product) return null
  const query = new URLSearchParams({ product_id: product.id })
  const [snapshot, history] = await Promise.allSettled([
    api<MarketSnapshot>('/market/latest?' + query, { signal }),
    api<HistoryQuote[]>('/market/history?' + query, { signal }),
  ])
  return { product, snapshot, history }
}

export function Overview({ accountPanel, onMarket, onForecast, onAccount }: {
  accountPanel?: (revision: number) => ReactNode; onMarket: () => void; onForecast: () => void; onAccount: () => void
}) {
  const [revision, setRevision] = useState(0)
  const [market, setMarket] = useState<PromiseSettledResult<Awaited<ReturnType<typeof loadMarket>>>>()
  const [forecast, setForecast] = useState<PromiseSettledResult<ForecastRecord | null>>()

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    void Promise.allSettled([loadMarket(signal), api<ForecastRecord | null>('/forecasts/latest', { signal })])
      .then(([nextMarket, nextForecast]) => {
        if (signal.aborted) return
        setMarket(nextMarket)
        setForecast(nextForecast)
      })
    return () => controller.abort()
  }, [revision])

  const quote = market?.status === 'fulfilled' ? market.value : null
  const latest = forecast?.status === 'fulfilled' ? forecast.value : null

  return <>
    <header className="workspace-title">
      <div><h1>Tổng quan</h1>{quote && <p>{quote.product.name} · {quote.product.region}</p>}</div>
      <button type="button" className="secondary" disabled={!market} onClick={() => {
        setMarket(undefined)
        setForecast(undefined)
        setRevision(value => value + 1)
      }}>Làm mới</button>
    </header>
    {accountPanel?.(revision)}
    <section aria-labelledby="overview-market">
      <div className="workspace-title overview-section-title">
        <h2 id="overview-market">Thị trường vàng</h2>
        <button type="button" className="secondary" onClick={onMarket}>Xem thị trường</button>
      </div>
      {!market && <p role="status">Đang tải báo giá…</p>}
      {market?.status === 'rejected' && <p className="notice" role="alert">{errorMessage(market.reason)}</p>}
      {market?.status === 'fulfilled' && !quote && <p>Chưa có sản phẩm trong danh mục.</p>}
      {quote?.snapshot.status === 'rejected' && <p className="notice" role="alert">{errorMessage(quote.snapshot.reason)}</p>}
      {quote?.snapshot.status === 'fulfilled' && <MarketQuotes snapshot={quote.snapshot.value} />}
    </section>
    {quote && <section className="card" aria-labelledby="overview-trend">
      <h2 id="overview-trend">Diễn biến giá SJC gần đây</h2>
      <IGoldAttribution />
      <p>Tối đa 30 ngày có giá chốt gần nhất.</p>
      {quote.history.status === 'rejected' ? <p className="notice" role="alert">{errorMessage(quote.history.reason)}</p>
        : quote.history.value.length > 0 ? <Suspense fallback={<p role="status">Đang tải biểu đồ…</p>}>
          <MarketHistoryChart history={quote.history.value} />
        </Suspense> : <p>Chưa có giá chốt trong lịch sử.</p>}
    </section>}
    <div className="overview-panels">
      <section className="card">
        <h2>Dự báo chính mới nhất</h2>
        {!forecast && <p role="status">Đang tải dự báo…</p>}
        {forecast?.status === 'rejected' && <p className="notice" role="alert">{errorMessage(forecast.reason)}</p>}
        {forecast?.status === 'fulfilled' && !latest && <p>Chưa có dự báo phát hành.</p>}
        {latest && <>
          <p>Giá cửa hàng mua vào dự báo cuối ngày {latest.target_date.split('-').reverse().join('/')}</p>
          <p><strong>{number.format(latest.predicted_price)} ₫/lượng</strong> · {statusLabels[latest.status]}</p>
          {latest.actual_price !== null && <p>Giá mua vào đã chốt <strong>{number.format(latest.actual_price)} ₫/lượng</strong></p>}
          <p>Phát hành {localTime.format(new Date(latest.issued_at))} (giờ Việt Nam)</p>
          <IGoldAttribution forecast />
        </>}
        <button type="button" className="secondary" onClick={onForecast}>Xem dự báo</button>
      </section>
      {!accountPanel && <section className="card">
        <h2>Tài sản của tôi</h2>
        <p>Đăng nhập để theo dõi giao dịch và tài sản vàng cá nhân.</p>
        <button type="button" onClick={onAccount}>Đăng nhập</button>
      </section>}
    </div>
  </>
}
