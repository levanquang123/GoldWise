import { lazy, Suspense, useEffect, useState } from 'react'
import { api, apiUrl, errorMessage, type DecimalValue } from './api'
import { IGoldAttribution } from './IGoldAttribution'

export type ForecastRecord = {
  id: number; product_id: string; model_name: string; version: string; source: string; base_date: string
  base_price: DecimalValue; predicted_price: DecimalValue; issued_at: string
  target_date: string; target_at: string; actual_price: DecimalValue | null
  absolute_error: DecimalValue | null
  status: 'active' | 'awaiting_actual' | 'settled'
}
type Impact = {
  status: 'ready' | 'no_forecast' | 'no_holding' | 'no_quote' | 'stale_quote'
  forecast: ForecastRecord | null; quantity_gram: DecimalValue | null
  current_buy: DecimalValue | null; current_quote_observed_at: string | null; value_change: DecimalValue | null
}
type ShadowForecast = {
  policy: string; target_date: string; base_date: string; issued_at: string
  naive_price: DecimalValue; candidate_price: DecimalValue
}
type Scores = {
  mae: number; mse: number; rmse: number; mape_percent: number; r2: number; directional_accuracy_percent: number
}
type Evaluation = {
  model_name: string; version: string; dataset_version: string; selected: boolean
  test_start: string; test_end: string; sample_count: number; validation: Scores; test: Scores
}

const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const quantity = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 6 })
const signed = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2, signDisplay: 'exceptZero' })
const decimal = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 4 })
const localTime = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short' })
const day = (value: string) => value.split('-').reverse().join('/')
const timestamp = (value: string) => localTime.format(new Date(value))
const names: Record<string, string> = { naive: 'Naive', linear: 'Hồi quy tuyến tính', xgboost_v1: 'XGBoost V1' }
const ForecastHistoryChart = lazy(() => import('./ForecastHistoryChart'))
const showBacktestChart = (import.meta.env.VITE_SHOW_BACKTEST_CHART ?? String(import.meta.env.DEV)) === 'true'
export const statusLabels: Record<ForecastRecord['status'], string> = {
  active: 'Trong ngày dự báo', awaiting_actual: 'Chờ giá chốt thực tế', settled: 'Đã có giá chốt thực tế',
}

function PrivateForecasts({ revision }: { revision: number }) {
  const [records, setRecords] = useState<ShadowForecast[] | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void api<ShadowForecast[]>('/forecasts/shadow', { session: true, signal: controller.signal })
      .then(rows => { if (!controller.signal.aborted) setRecords(rows) })
      .catch(() => { if (!controller.signal.aborted) setRecords(null) })
    return () => controller.abort()
  }, [revision])

  if (records === null) return null
  return <section className="card">
    <h2>Dự báo sơ bộ 20:00 · Riêng tư</h2>
    <p>Đây là dự báo thử nghiệm, chưa được kiểm chứng dài hạn.</p>
    {records.length ? records.map(record => <article key={`${record.policy}-${record.target_date}`}>
      <h3>Ngày mục tiêu {day(record.target_date)}</h3>
      <p>Giá tham chiếu chốt ngày {day(record.base_date)} · Phát hành {timestamp(record.issued_at)} (giờ Việt Nam)</p>
      <div className="metrics forecast-metrics">
        <div><span>Naive</span><strong>{number.format(record.naive_price)} ₫/lượng</strong></div>
        <div><span>XGBoost lợi suất</span><strong>{number.format(record.candidate_price)} ₫/lượng</strong></div>
      </div>
    </article>) : <p>Chưa có lượt chạy kín đã lưu.</p>}
  </section>
}

export function ForecastPage({ signedIn }: { signedIn: boolean }) {
  const [latest, setLatest] = useState<ForecastRecord | null>(null)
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
      api<ForecastRecord | null>('/forecasts/latest', { signal }),
      api<ForecastRecord[]>('/forecasts/history', { signal }),
    ]).then(([record, rows]) => {
      if (!signal.aborted) {
        setLatest(record)
        setHistory(rows)
      }
    }).catch(error => {
      if (!signal.aborted) setError(errorMessage(error))
    }).finally(() => {
      if (!signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [revision])

  const comparisons = latest ? history.filter(row =>
    row.id !== latest.id && row.target_date === latest.target_date && row.product_id === latest.product_id
    && row.version === latest.version,
  ) : []

  return <>
    <header className="workspace-title">
      <div><h1>Dự báo giá SJC</h1><p>Giá cửa hàng mua vào vàng miếng SJC tại TP. Hồ Chí Minh, tính theo đồng/lượng.</p></div>
      <button type="button" className="secondary" disabled={loading} onClick={() => setRevision(value => value + 1)}>Làm mới</button>
    </header>
    {loading && <p role="status">Đang tải dự báo…</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    {!loading && !error && <section className="card">
      <h2>Dự báo chính · Bản cập nhật sau giá chốt</h2>
      {latest ? <>
        <div className="metrics forecast-metrics">
          <div><span>Dự báo giá chốt ngày {day(latest.target_date)}</span><strong>{number.format(latest.predicted_price)} ₫/lượng</strong></div>
          {latest.actual_price !== null && <div><span>Giá chốt thực tế</span><strong>{number.format(latest.actual_price)} ₫/lượng</strong></div>}
        </div>
        {latest.actual_price === null && <p>{statusLabels[latest.status]}</p>}
        <p>{latest.model_name === 'naive' ? 'Phương pháp Naive lấy giá mua vào chốt ngày gần nhất làm dự báo.' : `Phương pháp ${names[latest.model_name] ?? latest.model_name}.`}</p>
        <p>Giá mua vào tham chiếu chốt ngày {day(latest.base_date)} là {number.format(latest.base_price)} ₫/lượng.</p>
        <p>Phát hành lúc {timestamp(latest.issued_at)} (giờ Việt Nam).</p>
        <IGoldAttribution forecast />
      </> : <p>Chưa có dự báo được phát hành.</p>}
      <p>Bản dự báo sơ bộ buổi tối chưa được công bố.</p>
    </section>}
    {signedIn && <PrivateForecasts revision={revision} />}
    {!loading && !error && latest && comparisons.length > 0 && <section className="card">
      <h2>So sánh mô hình thực nghiệm ngày {day(latest.target_date)}</h2>
      <p>Các kết quả dưới đây dùng để so sánh với dự báo chính.</p>
      <div className="metrics forecast-metrics">
        {comparisons.map(row => <div key={row.id}>
          <span>{names[row.model_name] ?? row.model_name}</span>
          <strong>{number.format(row.predicted_price)} ₫/lượng</strong>
          <span>Giá tham chiếu ngày {day(row.base_date)}</span>
          <span>Phát hành {timestamp(row.issued_at)}</span>
        </div>)}
      </div>
    </section>}
    {!loading && !error && history.length > 0 && <section className="card">
      <h2>Đối chiếu dự báo với giá chốt thực tế</h2>
      <Suspense fallback={<p role="status">Đang tải biểu đồ đối chiếu…</p>}>
        <ForecastHistoryChart history={history} modelLabels={names} />
      </Suspense>
      <details className="forecast-table">
        <summary>Xem bảng dự báo đã phát hành</summary>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Ngày dự báo</th><th>Ngày tham chiếu</th><th>Mô hình</th><th>Phát hành</th><th>Dự báo (₫/lượng)</th><th>Giá chốt thực tế (₫/lượng)</th><th>Chênh lệch tuyệt đối (₫/lượng)</th><th>Trạng thái</th></tr></thead>
            <tbody>{history.map(row => <tr key={row.id}>
              <td>{day(row.target_date)}</td><td>{day(row.base_date)}</td>
              <td>{names[row.model_name] ?? row.model_name}</td><td>{timestamp(row.issued_at)}</td>
              <td>{number.format(row.predicted_price)}</td><td>{row.actual_price === null ? '—' : number.format(row.actual_price)}</td>
              <td>{row.absolute_error == null ? '—' : number.format(row.absolute_error)}</td>
              <td>{statusLabels[row.status]}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </details>
    </section>}
  </>
}

export function EvaluationPage() {
  const [models, setModels] = useState<Evaluation[]>([])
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
    void api<Evaluation[]>('/evaluation/models', { signal })
      .then(rows => { if (!signal.aborted) setModels(rows) })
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

  return <>
    <header className="workspace-title">
      <div><h1>Đánh giá mô hình</h1><p>Kiểm thử dự báo trên dữ liệu giá chốt lịch sử.</p></div>
      <button className="secondary" onClick={() => setRevision(value => value + 1)} disabled={loading}>Làm mới</button>
    </header>
    {loading && <p role="status">Đang tải kết quả đánh giá…</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    {!loading && !error && !models.length && <p>Chưa có kết quả đánh giá.</p>}
    {!loading && !error && models.length > 0 && <section className="card">
      <h2>Kết quả backtest</h2>
      <IGoldAttribution />
      <p>{models[0].sample_count} kỳ kiểm thử · {day(models[0].test_start)}–{day(models[0].test_end)}</p>
      {selected && <p>GoldWise dùng {names[selected.model_name] ?? selected.model_name} làm dự báo chính vì phương pháp này có sai số tuyệt đối trung bình (MAE) thấp nhất trên tập dùng để chọn mô hình.</p>}
      {comparable ? <figure className="price-chart">
        <figcaption>So sánh RMSE trên tập test (đồng/lượng)</figcaption>
        <ul className="model-bars">
          {models.map(model => <li key={model.model_name}>
            <span>{names[model.model_name] ?? model.model_name}</span><strong>{number.format(model.test.rmse)} ₫</strong>
            <span className="model-bar-track" aria-hidden="true">
              <span style={{ width: `${maxRmse > 0 ? model.test.rmse / maxRmse * 100 : 0}%` }} />
            </span>
          </li>)}
        </ul>
      </figure> : <p>Chưa có kết quả trên cùng tập test để so sánh RMSE.</p>}
      <div className="table-scroll">
        <table>
          <thead><tr><th>Mô hình</th><th>MAE validation</th><th>MAE test</th><th>RMSE test</th><th>MAPE</th><th>R²</th><th>Đúng hướng</th></tr></thead>
          <tbody>{models.map(model => <tr key={model.model_name}>
            <td>{names[model.model_name] ?? model.model_name}</td>
            <td>{number.format(model.validation.mae)} ₫</td><td>{number.format(model.test.mae)} ₫</td>
            <td>{number.format(model.test.rmse)} ₫</td><td>{decimal.format(model.test.mape_percent)}%</td>
            <td>{decimal.format(model.test.r2)}</td><td>{number.format(model.test.directional_accuracy_percent)}%</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p>MAE và RMSE tính theo đồng/lượng. Đúng hướng so với giá tham chiếu, với chênh lệch trong ±1 đồng/lượng được tính là đi ngang trong thực nghiệm V1.</p>
      {showBacktestChart && (chartError ? <p>Biểu đồ backtest chưa khả dụng.</p> : <img className="backtest-chart"
        key={revision} src={apiUrl('/evaluation/backtest/chart')}
        alt="Giá thực tế và giá dự báo trên tập test, kèm biểu đồ so sánh MAE của ba phương pháp."
        onError={() => setChartError(true)} />)}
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
    {error ? <p className="error" role="alert">{error}</p> : !impact ? <p role="status">Đang tải ước tính…</p>
      : impact.status !== 'ready' ? <p>{impactMessages[impact.status]}</p>
      : impact.forecast && impact.quantity_gram !== null && impact.current_buy !== null && impact.value_change !== null && <>
        <p><strong>{signed.format(impact.value_change)} ₫</strong> giá trị ước tính cho {quantity.format(impact.quantity_gram)} gram SJC TP.HCM.</p>
        <p>Giá mua vào dùng để so sánh {number.format(impact.current_buy)} ₫/lượng
          {impact.current_quote_observed_at && ` · ${timestamp(impact.current_quote_observed_at)}`}.
          Giá mua vào dự báo {number.format(impact.forecast.predicted_price)} ₫/lượng cho kỳ {day(impact.forecast.target_date)}.</p>
        <IGoldAttribution forecast />
      </>}
  </section>
}
