import { useEffect, useState } from 'react'
import { Icon } from './Icon'

type Preference = 'light' | 'dark' | 'system'
const options = [
  { value: 'light', label: 'Sáng', icon: 'sun' },
  { value: 'dark', label: 'Tối', icon: 'moon' },
  { value: 'system', label: 'Theo hệ thống', icon: 'system' },
] as const

function initialPreference(): Preference {
  try {
    const preference = localStorage.getItem('goldwise.theme')
    if (preference === 'light' || preference === 'dark') return preference
  } catch { /* Theme still works when browser storage is disabled. */ }
  return 'system'
}

export function ThemePicker() {
  const [preference, setPreference] = useState(initialPreference)

  useEffect(() => {
    const system = matchMedia('(prefers-color-scheme: dark)')
    const apply = () => {
      const root = document.documentElement
      root.dataset.theme = preference === 'system' ? (system.matches ? 'dark' : 'light') : preference
      root.style.colorScheme = root.dataset.theme
      root.style.backgroundColor = ''
    }
    apply()
    if (preference === 'system') system.addEventListener('change', apply)
    return () => system.removeEventListener('change', apply)
  }, [preference])

  return <div className="theme-picker" role="radiogroup" aria-label="Giao diện">
    {options.map(({ value, label, icon }) => <label key={value} title={label}>
      <input type="radio" name="goldwise-theme" aria-label={label} checked={preference === value} onChange={() => {
        setPreference(value)
        try { localStorage.setItem('goldwise.theme', value) } catch { /* Keep the in-memory selection. */ }
      }} />
      <span><Icon name={icon} /></span>
    </label>)}
  </div>
}
