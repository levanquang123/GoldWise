export function IGoldAttribution({ forecast = false }: { forecast?: boolean }) {
  return <p className="igold-attribution">
    <a href="https://igoldvn.com/">Dữ liệu: iGold</a>
    {' · '}{forecast ? 'Dữ liệu và dự báo chỉ mang tính tham khảo.' : 'Dữ liệu chỉ mang tính tham khảo.'}
  </p>
}
