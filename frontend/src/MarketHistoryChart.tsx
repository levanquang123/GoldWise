import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { DecimalValue } from './api'

export type HistoryQuote = { business_date: string; buy_price: DecimalValue; sell_price: DecimalValue }

const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const chartDay = new Intl.DateTimeFormat('vi-VN', { timeZone: 'UTC', day: '2-digit', month: '2-digit' })
const chartFullDay = new Intl.DateTimeFormat('vi-VN', { timeZone: 'UTC', dateStyle: 'short' })

export default function MarketHistoryChart({ history }: { history: HistoryQuote[] }) {
  const points = history.map(quote => ({
    time: Date.parse(quote.business_date),
    buy: Number(quote.buy_price),
    sell: Number(quote.sell_price),
  })).sort((a, b) => a.time - b.time)
  const lastIndex = points.length - 1
  const ticks = [...new Set([0, Math.round(lastIndex / 3), Math.round(lastIndex * 2 / 3), lastIndex])]
    .map(index => points[index].time)

  return <figure className="price-chart">
    <figcaption>Giá mua vào và bán ra theo ngày (triệu đồng/lượng)</figcaption>
    <ResponsiveContainer width="100%" height={280}>
      <LineChart title="Lịch sử giá chốt SJC từ iGold" data={points}
        margin={{ top: 12, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} stroke="#d9dee7" />
        <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} ticks={ticks}
          tickFormatter={time => chartDay.format(time)} minTickGap={14} tick={{ fontSize: 12 }} />
        <YAxis width={48} domain={['auto', 'auto']} tickFormatter={price => number.format(price / 1_000_000)}
          tick={{ fontSize: 12 }} />
        <Tooltip labelFormatter={time => chartFullDay.format(Number(time))}
          formatter={value => `${number.format(Number(value))} ₫/lượng`} />
        <Legend />
        <Line type="linear" dataKey="buy" name="Cửa hàng mua vào" stroke="#155e75" strokeWidth={2.5}
          dot={lastIndex === 0} isAnimationActive={false} />
        <Line type="linear" dataKey="sell" name="Cửa hàng bán ra" stroke="#8a540c" strokeWidth={2.5}
          strokeDasharray="6 3" dot={lastIndex === 0} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  </figure>
}
