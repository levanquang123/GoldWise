import { lazy, Suspense, useEffect, useState } from 'react'
import { api, apiUrl, errorMessage, type DecimalValue } from './api'
import { IGoldAttribution } from './IGoldAttribution'
import { displayPercent, gramsPerLuong, vietnamDay as day, vietnamTimestamp as timestamp } from './format'

export type ForecastRecord = {
  id: number; product_id: string; model_name: string; version: string; source: string; base_date: string
  base_price: DecimalValue; base_sell_price: DecimalValue; predicted_price: DecimalValue; issued_at: string
  predicted_sell_price: DecimalValue | null; publication_date: string | null
  target_date: string; target_at: string; actual_price: DecimalValue | null
  actual_sell_price: DecimalValue | null; absolute_error: DecimalValue | null; absolute_sell_error: DecimalValue | null
  status: 'active' | 'awaiting_actual' | 'settled'
}
export type ForecastDay = { target_date: string; forecast: ForecastRecord | null }
type Impact = {
  status: 'ready' | 'no_forecast' | 'no_holding' | 'no_quote' | 'stale_quote'
  forecast: ForecastRecord | null; quantity_gram: DecimalValue | null
  current_buy: DecimalValue | null; current_quote_observed_at: string | null; value_change: DecimalValue | null
}
type Scores = {
  mae: number; mse: number; rmse: number; mape_percent: number; r2: number; directional_accuracy_percent: number
}
type Evaluation = {
  model_name: string; version: string; dataset_version: string; selected: boolean
  test_start: string; test_end: string; sample_count: number; validation: Scores; test: Scores
}
type LiveEvaluation = {
  model_name: string; version: string; horizon_days: number
  buy_samples: number; buy_mae: number | null; sell_samples: number; sell_mae: number | null
}

const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const quantity = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 6 })
const signed = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2, signDisplay: 'exceptZero' })
const decimal = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 4 })
const price = (value: DecimalValue | number | null) => value == null ? '—' : number.format(value)
const names: Record<string, string> = { naive: 'Naive', linear: 'Hồi quy tuyến tính', xgboost_v1: 'XGBoost V1' }
const ForecastHistoryChart = lazy(() => import('./ForecastHistoryChart'))
const showBacktestChart = (import.meta.env.VITE_SHOW_BACKTEST_CHART ?? String(import.meta.env.DEV)) === 'true'
export const statusLabels: Record<ForecastRecord['status'], string> = {
  active: 'Đã phát hành', awaiting_actual: 'Chờ giá chốt thực tế', settled: 'Đã có giá chốt thực tế',
}

function ForecastIssue({ forecast }: { forecast: ForecastRecord }) {
  return <p className="forecast-issue">Cập nhật {timestamp(forecast.issued_at)} · Giá chốt iGold ngày {day(forecast.base_date)}</p>
}

function ForecastChange({ label, today, tomorrow }: { label: string; today: DecimalValue | null; tomorrow: DecimalValue | null }) {
  const base = Number(today)
  if (today === null || tomorrow === null || base <= 0) return <div><dt>{label}</dt><dd>Chưa đủ dữ liệu</dd></div>

  const change = Math.round((Number(tomorrow) - base) * 100) / 100
  const state = change > 0 ? 'positive' : change < 0 ? 'negative' : 'neutral'
  const direction = change > 0 ? 'Tăng' : 'Giảm'
  return <div><dt>{label}</dt><dd className={state}>
    {change === 0 ? <span>Không thay đổi so với hôm nay</span>
      : <><span>{direction}</span> <strong>{signed.format(change)} ₫/lượng</strong> <span>({displayPercent(change, base)})</span></>}
  </dd></div>
}

export function ForecastDays({ days, compact = false }: { days: ForecastDay[]; compact?: boolean }) {
  const today = days[0]?.forecast
  const tomorrow = days[1]?.forecast
  const unchanged = today && tomorrow && today.predicted_sell_price !== null && tomorrow.predicted_sell_price !== null
    && Number(today.predicted_price) === Number(tomorrow.predicted_price)
    && Number(today.predicted_sell_price) === Number(tomorrow.predicted_sell_price)
  const sharedIssue = today && tomorrow && today.model_name === tomorrow.model_name && today.version === tomorrow.version
    && today.base_date === tomorrow.base_date && today.issued_at === tomorrow.issued_at
  return <>
    <div className="forecast-days">{days.map(({ target_date, forecast }, index) => <article className="forecast-day" key={target_date}>
      <h3>{index === 0 ? 'Hôm nay' : 'Ngày mai'} <time dateTime={target_date}>{day(target_date)}</time></h3>
      {forecast ? <>
        <div className="metrics forecast-metrics">
          <div><span>Cửa hàng mua vào</span><strong>{price(forecast.predicted_price)} ₫/lượng</strong></div>
          <div><span>Cửa hàng bán ra</span><strong>{forecast.predicted_sell_price == null
            ? 'Chưa có dự báo' : `${price(forecast.predicted_sell_price)} ₫/lượng`}</strong></div>
        </div>
        {!sharedIssue && <ForecastIssue forecast={forecast} />}
        {!compact && forecast.actual_price !== null && <p>
          Giá chốt thực tế {price(forecast.actual_price)} mua vào và {price(forecast.actual_sell_price)} bán ra (₫/lượng).
        </p>}
      </> : <p>Chưa có dự báo giá chốt cho ngày này.</p>}
    </article>)}</div>
    {today && tomorrow && <div className="forecast-change">
      <h3>Ngày mai so với hôm nay</h3>
      {unchanged ? <p>Không thay đổi so với hôm nay ở cả giá mua vào và bán ra.</p> : <dl>
        <ForecastChange label="Cửa hàng mua vào" today={today.predicted_price} tomorrow={tomorrow.predicted_price} />
        <ForecastChange label="Cửa hàng bán ra" today={today.predicted_sell_price} tomorrow={tomorrow.predicted_sell_price} />
      </dl>}
    </div>}
    {sharedIssue && <ForecastIssue forecast={today} />}
    {days.some(day => day.forecast) && <IGoldAttribution forecast />}
  </>
}

export function ForecastPage() {
  const [days, setDays] = useState<ForecastDay[]>([])
  const [history, setHistory] = useState<ForecastRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setError('')
    setLoading(true)
    void Promise.all([
      api<ForecastDay[]>('/forecasts/upcoming', { signal }),
      api<ForecastRecord[]>('/forecasts/history', { signal }),
    ]).then(([upcoming, rows]) => {
      if (!signal.aborted) {
        setDays(upcoming)
        setHistory(rows)
      }
    }).catch(error => {
      if (!signal.aborted) setError(errorMessage(error))
    }).finally(() => {
      if (!signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [revision])

  const mainModel = days.find(day => day.forecast)?.forecast?.model_name ?? 'naive'
  const mainHistory = history.filter(row => row.model_name === mainModel)

  return <>
    <header className="workspace-title">
      <div><h1>Dự báo giá SJC</h1><p>Vàng miếng SJC tại TP. Hồ Chí Minh · đồng/lượng</p></div>
      <button type="button" className="secondary" disabled={loading} onClick={() => setRevision(value => value + 1)}>Làm mới</button>
    </header>
    {loading && <p className="loading-state" role="status">Đang tải dự báo…</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    {!loading && !error && <section className="card">
      <h2>Dự báo giá chốt hôm nay và ngày mai</h2>
      <ForecastDays days={days} />
      <p className="forecast-issue">Giá chốt thực tế có thể khác dự báo.</p>
    </section>}
    {!loading && !error && mainHistory.length > 0 && <section className="card">
      <h2>Đối chiếu dự báo với giá chốt thực tế</h2>
      <Suspense fallback={<p className="loading-state" role="status">Đang tải biểu đồ đối chiếu…</p>}>
        <ForecastHistoryChart history={mainHistory} modelLabels={{ [mainModel]: 'Dự báo' }} />
      </Suspense>
    </section>}
  </>
}

function PublishedForecastDetails() {
  const [history, setHistory] = useState<ForecastRecord[]>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    void api<ForecastRecord[]>('/forecasts/history', { signal: controller.signal })
      .then(rows => { if (!controller.signal.aborted) setHistory(rows) })
      .catch(failure => { if (!controller.signal.aborted) setError(errorMessage(failure)) })
    return () => controller.abort()
  }, [])
  if (error) return <p className="notice" role="alert">{error}</p>
  if (!history) return <p role="status">Đang tải dự báo đã phát hành…</p>
  if (!history.length) return <p>Chưa có dự báo đã phát hành.</p>
  return <>
    <p>Giá và sai số tính theo đồng/lượng.</p>
    <div className="table-scroll" role="region" tabIndex={0} aria-label="Bảng dự báo đã phát hành, có thể cuộn ngang">
      <table className="forecast-history-table">
        <thead><tr><th>Ngày dự báo</th><th>Ngày tham chiếu</th><th>Mô hình</th><th>Phát hành</th><th>Dự báo mua vào / bán ra</th><th>Giá chốt mua vào / bán ra</th><th>Sai số mua vào / bán ra</th><th>Trạng thái</th></tr></thead>
        <tbody>{history.map(row => <tr key={row.id}>
          <td>{day(row.target_date)}</td><td>{day(row.base_date)}</td>
          <td>{names[row.model_name] ?? row.model_name}</td><td>{timestamp(row.issued_at)}</td>
          <td>{price(row.predicted_price)} / {price(row.predicted_sell_price)}</td>
          <td>{price(row.actual_price)} / {price(row.actual_sell_price)}</td>
          <td>{price(row.absolute_error)} / {price(row.absolute_sell_error)}</td>
          <td>{statusLabels[row.status]}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </>
}

type RollingCell = { side: 'buy' | 'sell'; horizon: number; samples: number; mae: number }
type RollingEvaluation = { version: string; selected: string; macro_mae: Record<string, number>
  validation: Record<string, RollingCell[]>; test: Record<string, RollingCell[]> }

export function EvaluationPage() {
  const [showPublished, setShowPublished] = useState(false)
  const [models, setModels] = useState<Evaluation[]>([])
  const [live, setLive] = useState<LiveEvaluation[]>([])
  const [rolling, setRolling] = useState<RollingEvaluation | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [chartError, setChartError] = useState(false)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setError('')
    setChartError(false)
    setLoading(true)
    void Promise.all([api<Evaluation[]>('/evaluation/models', { signal }), api<LiveEvaluation[]>('/evaluation/live', { signal }),
      api<RollingEvaluation | null>('/evaluation/rolling', { signal }).catch(error => {
        if (error?.status === 404) return null
        throw error
      })])
      .then(([rows, results, experiment]) => { if (!signal.aborted) { setModels(rows); setLive(results); setRolling(experiment) } })
      .catch(error => { if (!signal.aborted) setError(errorMessage(error)) })
      .finally(() => { if (!signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [revision])
  const selected = models.find(model => model.selected)
  const testWindow = models[0]
  const comparable = testWindow && models.every(model =>
    model.dataset_version === testWindow.dataset_version && model.test_start === testWindow.test_start
    && model.test_end === testWindow.test_end && model.sample_count === testWindow.sample_count,
  )
  const maxRmse = Math.max(0, ...models.map(model => model.test.rmse))
  const livePeriods = [1, 2, 3].flatMap(horizon =>
    (rolling || horizon === 1 ? ['naive', 'linear', 'xgboost_v1'] : ['naive']).map(model => ({
      horizon, model, result: live.find(row => row.horizon_days === horizon && row.model_name === model
        && (!rolling || row.version === rolling.version)),
    })),
  )

  return <>
    <header className="workspace-title">
      <div><h1>Đánh giá mô hình</h1><p>Kiểm thử dự báo trên dữ liệu giá chốt lịch sử.</p></div>
      <button className="secondary" onClick={() => setRevision(value => value + 1)} disabled={loading}>Làm mới</button>
    </header>
    {loading && <p className="loading-state" role="status">Đang tải kết quả đánh giá…</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    {!loading && !error && !models.length && <p>Chưa có kết quả đánh giá.</p>}
    {!loading && !error && models.length > 0 && <section className="card">
      <h2>Kiểm thử lịch sử · Giá mua vào kỳ kế tiếp</h2>
      <IGoldAttribution />
      <p>{models[0].sample_count} kỳ kiểm thử · {day(models[0].test_start)}–{day(models[0].test_end)}</p>
      {selected && <p>GoldWise dùng {names[selected.model_name] ?? selected.model_name} làm dự báo chính vì phương pháp này có sai số tuyệt đối trung bình (MAE) thấp nhất trên tập dùng để chọn mô hình.</p>}
      {comparable ? <figure className="price-chart">
        <figcaption>Sai số RMSE trên tập kiểm thử (đồng/lượng) · thấp hơn là tốt hơn</figcaption>
        <ul className="model-bars">
          {models.map(model => <li key={model.model_name}>
            <span>{names[model.model_name] ?? model.model_name}</span><strong>{number.format(model.test.rmse)} ₫</strong>
            <span className="model-bar-track" aria-hidden="true">
              <span style={{ width: `${maxRmse > 0 ? model.test.rmse / maxRmse * 100 : 0}%` }} />
            </span>
          </li>)}
        </ul>
      </figure> : <p>Chưa có kết quả trên cùng tập test để so sánh RMSE.</p>}
      <div className="table-scroll" role="region" tabIndex={0} aria-label="Bảng kiểm thử kỳ kế tiếp, có thể cuộn ngang">
        <table className="evaluation-legacy-table">
          <thead><tr><th>Mô hình</th><th>MAE chọn mô hình</th><th>MAE kiểm thử</th><th>RMSE</th><th>MSE (₫²/lượng²)</th><th>MAPE</th><th>R²</th><th>Đúng hướng</th></tr></thead>
          <tbody>{models.map(model => <tr key={model.model_name}>
            <td>{names[model.model_name] ?? model.model_name}</td>
            <td>{number.format(model.validation.mae)} ₫</td><td>{number.format(model.test.mae)} ₫</td>
            <td>{number.format(model.test.rmse)} ₫</td><td>{number.format(model.test.mse)}</td><td>{decimal.format(model.test.mape_percent)}%</td>
            <td>{decimal.format(model.test.r2)}</td><td>{number.format(model.test.directional_accuracy_percent)}%</td>
          </tr>)}</tbody>
        </table>
      </div>
      <details className="metric-glossary">
        <summary>Cách đọc các chỉ số</summary>
        <dl>
          <div><dt>MAE</dt><dd>Mỗi lần dự báo lệch trung bình bao nhiêu đồng mỗi lượng.</dd></div>
          <div><dt>MSE và RMSE</dt><dd>Sai số bình phương trung bình và căn bậc hai của nó. Hai chỉ số nhấn mạnh những lần sai nhiều.</dd></div>
          <div><dt>MAPE</dt><dd>Sai lệch tuyệt đối trung bình tính theo phần trăm giá thật.</dd></div>
          <div><dt>R²</dt><dd>Mức độ dự báo theo sát biến động thực tế. Gần 1 là tốt hơn, giá trị có thể âm.</dd></div>
          <div><dt>Đúng hướng</dt><dd>Tỷ lệ dự báo đúng xu hướng tăng, giảm hoặc đi ngang.</dd></div>
        </dl>
      </details>
      <p>MAE và RMSE tính theo đồng/lượng. Đúng hướng so với giá tham chiếu, với chênh lệch trong ±1 đồng/lượng được tính là đi ngang trong thực nghiệm V1.</p>
      {showBacktestChart && (chartError ? <p>Biểu đồ backtest chưa khả dụng.</p> : <img className="backtest-chart"
        key={revision} src={apiUrl('/evaluation/backtest/chart')}
        alt="Giá thực tế và giá dự báo trên tập test, kèm biểu đồ so sánh MAE của ba phương pháp."
        onError={() => setChartError(true)} />)}
    </section>}
    {rolling && !loading && !error && <section className="card">
      <h2>Thực nghiệm hai phía giá và ba kỳ dự báo</h2>
      <p>{names[rolling.selected]} được chọn theo MAE trung bình sáu nhóm trên validation ({price(rolling.macro_mae[rolling.selected])} đồng/lượng). Tập test dùng để đánh giá hồi cứu.</p>
      <div className="table-scroll" role="region" tabIndex={0} aria-label="Bảng thực nghiệm ba kỳ, có thể cuộn ngang"><table className="evaluation-rolling-table">
        <thead><tr><th>Mô hình</th><th>Phía giá</th><th>Kỳ</th><th>Mẫu validation</th><th>MAE validation</th><th>Mẫu test</th><th>MAE test</th></tr></thead>
        <tbody>{Object.entries(rolling.test).flatMap(([model, cells]) => cells.map(cell => {
          const validation = rolling.validation[model].find(row => row.side === cell.side && row.horizon === cell.horizon)
          return <tr key={`${model}-${cell.side}-${cell.horizon}`}>
            <td>{names[model] ?? model}</td><td>{cell.side === 'buy' ? 'Mua vào' : 'Bán ra'}</td><td>{cell.horizon} ngày</td>
            <td>{validation?.samples ?? '—'}</td><td>{price(validation?.mae ?? null)}</td>
            <td>{cell.samples}</td><td>{price(cell.mae)}</td>
          </tr>
        }))}</tbody>
      </table></div>
    </section>}
    <section className="card">
      <h2>Dự báo đã phát hành theo mô hình</h2>
      <details className="forecast-table" onToggle={event => setShowPublished(event.currentTarget.open)}>
        <summary>Xem bảng đối chiếu và sai số</summary>
        {showPublished && <PublishedForecastDetails />}
      </details>
    </section>
    {!loading && !error && <section className="card">
      <h2>Đối chiếu dự báo sau phát hành</h2>
      <p>Kỳ dự báo tính theo số ngày từ ngày giá chốt tham chiếu. MAE tính theo đồng/lượng.</p>
      <div className="table-scroll" role="region" tabIndex={0} aria-label="Bảng đối chiếu sau phát hành, có thể cuộn ngang"><table className="evaluation-live-table">
        <thead><tr><th>Kỳ</th><th>Mô hình</th><th>Mẫu mua vào</th><th>MAE mua vào</th><th>Mẫu bán ra</th><th>MAE bán ra</th></tr></thead>
        <tbody>{livePeriods.map(({ horizon, model, result }) => <tr key={`${model}-${horizon}`}>
          <td>{horizon} ngày</td><td>{names[model]}</td>
          <td>{result?.buy_samples ?? 0}</td><td>{price(result?.buy_mae ?? null)}</td>
          <td>{result?.sell_samples ?? 0}</td><td>{price(result?.sell_mae ?? null)}</td>
        </tr>)}</tbody>
      </table></div>
      <p>MAE hiện khi đã có mẫu đối chiếu{rolling ? ' cho phiên bản ba kỳ' : ''}.</p>
    </section>}
    <section className="card">
      <h2>Kết quả nghiên cứu cải tiến</h2>
      <details className="forecast-table">
        <summary>Xem kết quả thực nghiệm ngoài bản đang chạy</summary>
        <ul>
          <li>Trên 100 ngày kiểm thử V1, XGBoost lợi suất giảm MAE từ 1.006.928 xuống 625.537 đồng/lượng. Naive đạt 589.000 đồng/lượng.</li>
          <li>Trên 80 ngày có cả LBMA và tỷ giá VCB, thêm hai nguồn nâng tỷ lệ đúng hướng từ 28,75% lên 37,50%, trong khi MAE tăng từ 1.271.978 lên 1.359.528 đồng/lượng.</li>
          <li>Trong phép thử 20:00 trên 360 ngày của chuỗi ứng viên, bộ đặc trưng tương đối giảm MAE XGBoost 2 năm xuống 1.577.151 đồng/lượng. Naive đạt 1.403.000 đồng/lượng trên cùng ngày.</li>
        </ul>
        <p>Các số liệu trên là kết quả hồi cứu theo từng cửa sổ dữ liệu. Ứng viên XGBoost lợi suất cần được kiểm chứng trên các kỳ mới trước khi cân nhắc phát hành.</p>
      </details>
    </section>
  </>
}

const impactMessages: Record<Exclude<Impact['status'], 'ready'>, string> = {
  no_forecast: 'Chưa có dự báo đang hiệu lực.',
  no_holding: 'Bạn chưa nắm giữ sản phẩm có dự báo.',
  no_quote: 'Chưa có báo giá mua vào để so sánh.',
  stale_quote: 'Báo giá mua vào đã cũ. Tạm dừng ước tính.',
}

function ImpactValues({ forecast, grams, currentBuy, observedAt, change }: {
  forecast: ForecastRecord; grams: DecimalValue; currentBuy: DecimalValue; observedAt: string | null; change: DecimalValue
}) {
  const weight = Number(grams) / gramsPerLuong
  const currentValue = weight * Number(currentBuy)
  const projectedValue = weight * Number(forecast.predicted_price)
  const rate = displayPercent(Number(change), currentValue)
  const differenceClass = Number(change) > 0 ? 'positive' : Number(change) < 0 ? 'negative' : undefined
  return <>
    <p>Kỳ dự báo {day(forecast.target_date)} · {quantity.format(grams)} g vàng SJC TP.HCM</p>
    <dl className="metrics impact-metrics">
      <div><dt>Giá trị hiện tại</dt><dd>{number.format(currentValue)} ₫</dd></div>
      <div><dt>Giá trị dự báo</dt><dd>{number.format(projectedValue)} ₫</dd></div>
      <div><dt>Chênh lệch ước tính</dt><dd className={differenceClass}>{signed.format(change)} ₫</dd></div>
      <div><dt>So với giá trị hiện tại</dt><dd className={differenceClass}>{rate ?? 'Chưa xác định'}</dd></div>
    </dl>
    <p>SJC mua vào {number.format(currentBuy)} ₫/lượng{observedAt && ` · ${timestamp(observedAt)} (giờ VN)`}.
      {' '}Giá mua vào dự báo {number.format(forecast.predicted_price)} ₫/lượng.</p>
    <IGoldAttribution forecast />
    <p>Ước tính theo lượng vàng đang giữ, với giả định khối lượng giữ nguyên. Giá chốt thực tế có thể khác.</p>
  </>
}

export function ForecastImpact({ revision }: { revision: number }) {
  const [impact, setImpact] = useState<Impact>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setImpact(undefined)
    setError('')
    void api<Impact>('/portfolio/forecast-impact', { session: true, signal })
      .then(value => { if (!signal.aborted) setImpact(value) })
      .catch(error => { if (!signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [revision])
  return <section className="card">
    <h2>Tác động dự báo đến tài sản</h2>
    {error ? <p className="error" role="alert">{error}</p> : !impact ? <p className="loading-state" role="status">Đang tải ước tính…</p>
      : impact.status !== 'ready' ? <p>{impactMessages[impact.status]}</p>
      : impact.forecast && impact.quantity_gram !== null && impact.current_buy !== null && impact.value_change !== null
        ? <ImpactValues forecast={impact.forecast} grams={impact.quantity_gram} currentBuy={impact.current_buy}
          observedAt={impact.current_quote_observed_at} change={impact.value_change} />
        : <p>Chưa đủ dữ liệu để ước tính.</p>}
  </section>
}
