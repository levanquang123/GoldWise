import type { Portfolio, Product } from './api'

const colors = ['var(--series-actual)', 'var(--series-secondary)', 'var(--forecast)', 'var(--allocation-extra)', 'var(--allocation-last)']
const grams = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 6 })
const percent = new Intl.NumberFormat('vi-VN', { style: 'percent', maximumFractionDigits: 2 })

export function PortfolioAllocation({ holdings, products }: {
  holdings: Portfolio['holdings']; products: Product[]
}) {
  const total = holdings.reduce((sum, holding) => sum + Number(holding.quantity_gram), 0)
  let offset = 0
  const slices = holdings.map((holding, index) => {
    const quantity = Number(holding.quantity_gram)
    const share = quantity / total
    const color = colors[index % colors.length]
    const start = offset
    offset += share
    return { ...holding, quantity, share, color, start, end: index === holdings.length - 1 ? 1 : offset }
  })
  const fill = slices.map(slice => `${slice.color} ${slice.start * 100}% ${slice.end * 100}%`).join(', ')

  return <figure className="price-chart">
    <figcaption>Phân bổ tài sản theo khối lượng vàng</figcaption>
    <div className="allocation-layout">
      <div className="allocation-ring" aria-hidden="true" style={{ background: `conic-gradient(${fill})` }}>
        <span>{grams.format(total)} g</span>
      </div>
      <ul className="allocation-key">
        {slices.map(slice => {
          const product = products.find(item => item.id === slice.product_id)
          return <li key={slice.product_id}>
            <span className="allocation-swatch" aria-hidden="true" style={{ background: slice.color }} />
            <span>{product ? `${product.name} · ${product.region}` : 'Sản phẩm vàng'}</span>
            <strong>{grams.format(slice.quantity)} g · {percent.format(slice.share)}</strong>
          </li>
        })}
      </ul>
    </div>
  </figure>
}
