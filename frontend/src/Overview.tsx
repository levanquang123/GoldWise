import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { api, errorMessage, type Product } from './api'
import { ForecastDays, type ForecastDay } from './Forecast'
import { IGoldAttribution } from './IGoldAttribution'
import { MarketQuotes, type MarketSnapshot } from './Market'
import type { HistoryQuote } from './MarketHistoryChart'
import { Icon } from './Icon'

const MarketHistoryChart = lazy(() => import('./MarketHistoryChart'))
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
  const [forecast, setForecast] = useState<PromiseSettledResult<ForecastDay[]>>()

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    void Promise.allSettled([loadMarket(signal), api<ForecastDay[]>('/forecasts/upcoming', { signal })])
      .then(([nextMarket, nextForecast]) => {
        if (signal.aborted) return
        setMarket(nextMarket)
        setForecast(nextForecast)
      })
    return () => controller.abort()
  }, [revision])

  const quote = market?.status === 'fulfilled' ? market.value : null

  return <>
    <header className="workspace-title">
      <div><h1>Tổng quan</h1>{quote && <p>{quote.product.name} · {quote.product.region}</p>}</div>
      <button type="button" className="secondary button-icon" disabled={!market} onClick={() => {
        setMarket(undefined)
        setForecast(undefined)
        setRevision(value => value + 1)
      }}><Icon name="refresh" />Làm mới</button>
    </header>
    {accountPanel?.(revision)}
    <section aria-labelledby="overview-market">
      <div className="workspace-title overview-section-title">
        <h2 id="overview-market">Thị trường vàng</h2>
        <button type="button" className="text-action button-icon" onClick={onMarket}>Xem thị trường <Icon name="arrow" /></button>
      </div>
      {!market && <p className="loading-state" role="status">Đang tải báo giá…</p>}
      {market?.status === 'rejected' && <p className="notice" role="alert">{errorMessage(market.reason)}</p>}
      {market?.status === 'fulfilled' && !quote && <p>Chưa có sản phẩm trong danh mục.</p>}
      {quote?.snapshot.status === 'rejected' && <p className="notice" role="alert">{errorMessage(quote.snapshot.reason)}</p>}
      {quote?.snapshot.status === 'fulfilled' && <MarketQuotes snapshot={quote.snapshot.value} compact />}
    </section>
    <div className="overview-panels">
      {quote && <section className="card overview-trend" aria-labelledby="overview-trend">
        <h2 id="overview-trend">Diễn biến giá SJC gần đây</h2>
        <IGoldAttribution />
        <p>Tối đa 30 ngày có giá chốt gần nhất.</p>
        {quote.history.status === 'rejected' ? <p className="notice" role="alert">{errorMessage(quote.history.reason)}</p>
          : quote.history.value.length > 0 ? <Suspense fallback={<p className="loading-state" role="status">Đang tải biểu đồ…</p>}>
            <MarketHistoryChart history={quote.history.value} />
          </Suspense> : <p>Chưa có giá chốt trong lịch sử.</p>}
      </section>}
      <section className="card overview-forecast">
        <h2>Dự báo giá chốt SJC</h2>
        {!forecast && <p className="loading-state" role="status">Đang tải dự báo…</p>}
        {forecast?.status === 'rejected' && <p className="notice" role="alert">{errorMessage(forecast.reason)}</p>}
        {forecast?.status === 'fulfilled' && <ForecastDays days={forecast.value} compact />}
        <button type="button" className="text-action button-icon" onClick={onForecast}>Xem dự báo <Icon name="arrow" /></button>
      </section>
    </div>
    {!accountPanel && <section className="card guest-portfolio">
      <h2 className="section-with-icon"><span className="icon-tile"><Icon name="wallet" /></span>Tài sản của tôi</h2>
      <p>Đăng nhập để theo dõi giao dịch và tài sản vàng cá nhân.</p>
      <button type="button" onClick={onAccount}>Đăng nhập</button>
    </section>}
  </>
}
