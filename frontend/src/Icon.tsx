const paths = {
  gold: 'M7 6h10l4 12H3L7 6Z M5 13h14',
  chart: 'M4 3v17h17 M7 15l4-5 4 2 5-6',
  globe: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z M2 12h20 M12 2a19 19 0 0 1 0 20 19 19 0 0 1 0-20Z',
  exchange: 'M3 8h17l-4-4 M21 16H4l4 4',
  wallet: 'M20 8V5H4v14h16v-3 M16 8h5v8h-5a4 4 0 0 1 0-8Z M16 12h1',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z M4 20a8 8 0 0 1 16 0',
  bot: 'M12 4v4 M9 4h6 M5 8h14v11H5z M2 12v4 M22 12v4 M9 12h.01 M15 12h.01 M10 16h4',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5 19 19 M19 5l-1.5 1.5 M6.5 17.5 5 19',
  moon: 'M20 15A8.5 8.5 0 0 1 9 4a8.5 8.5 0 1 0 11 11Z',
  system: 'M3 4h18v13H3z M8 21h8 M12 17v4',
  refresh: 'M20 11a8 8 0 0 0-14-5l-3 3 M3 4v5h5 M4 13a8 8 0 0 0 14 5l3-3 M21 20v-5h-5',
  arrow: 'M4 12h15 M13 6l6 6-6 6',
} as const

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg className="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>
}
