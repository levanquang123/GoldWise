export const vietnamDay = (value: string) => value.split('-').reverse().join('/')
export const gramsPerChi = 3.75
export const gramsPerLuong = 37.5

const signedPercent = new Intl.NumberFormat('vi-VN', { style: 'percent', maximumFractionDigits: 2, signDisplay: 'exceptZero' })

export function displayPercent(change: number, base: number) {
  return Number.isFinite(change) && Number.isFinite(base) && base > 0 ? signedPercent.format(change / base) : null
}

const dateTime = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  day: '2-digit', month: '2-digit', year: 'numeric',
})

export function vietnamTimestamp(value: string) {
  const parts = Object.fromEntries(dateTime.formatToParts(new Date(value)).map(part => [part.type, part.value]))
  return `${parts.hour}:${parts.minute} ${parts.day}/${parts.month}/${parts.year}`
}
