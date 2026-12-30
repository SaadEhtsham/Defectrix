import Icon from "./Icon";

const colors = { High: "#e15b64", Medium: "#e9a53a", Low: "#20a882" };

export function RiskDistribution({ distribution, average, total }: {
  distribution: Array<{ label: string; count: number; percent: number }>;
  average: number; total: number;
}) {
  const circumference = 2 * Math.PI * 54;
  const segments = distribution.map((item, index) => ({ ...item,
    offset: -distribution.slice(0, index).reduce((sum, previous) => sum + previous.percent, 0) * circumference }));
  return <section className="analytics-card"><div className="card-heading"><div><h2>Risk distribution</h2><p>Across {total} scored files</p></div><Icon name="chart" size={18} /></div>
    <div className="distribution-layout"><div className="donut-wrap"><svg viewBox="0 0 140 140" role="img" aria-label={`${total} scored files; average risk score ${(average * 100).toFixed(1)} percent`}>
      <circle cx="70" cy="70" r="54" fill="none" stroke="#eef1f6" strokeWidth="13" />
      {segments.map((item) => <circle key={item.label} cx="70" cy="70" r="54" fill="none" stroke={colors[item.label as keyof typeof colors]} strokeWidth="13"
        strokeDasharray={`${item.percent * circumference} ${circumference - item.percent * circumference}`} strokeDashoffset={item.offset} transform="rotate(-90 70 70)" />)}
      <text x="70" y="69" textAnchor="middle" className="donut-number">{(average * 100).toFixed(1)}<tspan className="donut-percent">%</tspan></text><text x="70" y="87" textAnchor="middle" className="donut-caption">avg. risk score</text>
    </svg></div><div className="distribution-legend">{distribution.map((item) => <div key={item.label}><span><i style={{ background: colors[item.label as keyof typeof colors] }} />{item.label} risk</span><strong>{item.count}</strong><small>{(item.percent * 100).toFixed(0)}%</small></div>)}</div></div>
    <div className="card-footnote"><Icon name="info" size={13} />Model scores, not confirmed bugs.</div>
  </section>;
}

export function LanguageRisk({ languages }: { languages: Array<{ language: string; count: number; averageProbability: number }> }) {
  return <section className="analytics-card"><div className="card-heading"><div><h2>Language risk overview</h2></div><Icon name="code" size={18} /></div>
    <div className="language-risk-list">{languages.map((item) => <div key={item.language} className="language-risk-row"><div><span className={`language-icon ${item.language === "Python" ? "python" : item.language === "Java" ? "java" : "cpp"}`}>{item.language === "Python" ? "Py" : item.language === "Java" ? "Ja" : "C+"}</span><strong>{item.language}</strong><small>{item.count} files</small><b>{(item.averageProbability * 100).toFixed(1)}%</b></div><div className="language-track"><span style={{ width: `${item.averageProbability * 100}%` }} /></div></div>)}
      {!languages.length && <p className="empty-state">Language analytics will appear when files can be scored.</p>}</div>
    <div className="card-footnote"><Icon name="info" size={13} />Bars show average risk score.</div>
  </section>;
}
