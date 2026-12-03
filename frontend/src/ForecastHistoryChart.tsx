import { useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ForecastRecord } from './Forecast'

const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const day = (value: string) => value.split('-').reverse().join('/')

export default function ForecastHistoryChart({ history, modelLabels }: {
  history: ForecastRecord[]; modelLabels: Record<string, string>
}) {
  const dates = [...new Set(history.map(row => row.target_date))].sort().reverse()
  const [selected, setSelected] = useState(dates[0])
  const date = dates.includes(selected) ? selected : dates[0]
  const rows = history.filter(row => row.target_date === date)
  const actual = rows.find(row => row.status === 'settled' && row.actual_price !== null)?.actual_price
  const chartRows: { name: string; predicted: number | null; actual: number | null }[] = rows.map(row => {
    const name = modelLabels[row.model_name] ?? row.model_name
    const multipleVersions = rows.some(other => other.model_name === row.model_name && other.id !== row.id)
    const label = multipleVersions ? `${name} · ${day(row.publication_date ?? row.base_date).slice(0, 5)}` : name
    return { name: label, predicted: Number(row.predicted_price), actual: null }
  })
  if (actual != null) chartRows.unshift({ name: 'Giá chốt iGold', predicted: null, actual: Number(actual) })

  return <figure className="price-chart">
    <figcaption>Đối chiếu giá mua vào SJC theo kỳ (triệu đồng/lượng)</figcaption>
    <label className="forecast-chart-filter">Kỳ đối chiếu<select value={date} onChange={event => setSelected(event.target.value)}>
      {dates.map(value => <option key={value} value={value}>{day(value)}</option>)}
    </select></label>
    {actual == null && <p>Chưa có giá chốt iGold cho kỳ này.</p>}
    <div className="forecast-chart-plot">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart title="So sánh dự báo đã phát hành với giá chốt" data={chartRows}
          margin={{ top: 14, right: 14, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="#d9dee7" />
          <XAxis dataKey="name" padding={{ left: 18, right: 18 }} tick={{ fontSize: 12 }}
            tickFormatter={name => name.startsWith('Hồi quy tuyến tính') ? name.replace('Hồi quy tuyến tính', 'Hồi quy') : name} />
          <YAxis width={48} domain={['auto', 'auto']} tickCount={5}
            tickFormatter={price => number.format(price / 1_000_000)} tick={{ fontSize: 12 }} />
          <Tooltip contentStyle={{ whiteSpace: 'normal' }} wrapperStyle={{ maxWidth: '100%' }}
            formatter={value => `${number.format(Number(value))} ₫/lượng`} />
          <Line dataKey="predicted" name="Giá dự báo" stroke="none" dot={{ r: 5, fill: '#155e75', stroke: '#155e75' }}
            activeDot={{ r: 7, fill: '#155e75' }} isAnimationActive={false} />
          <Line dataKey="actual" name="Giá thực tế" stroke="none" dot={{ r: 6, fill: '#8a540c', stroke: '#8a540c' }}
            activeDot={{ r: 8, fill: '#8a540c' }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  </figure>
}
