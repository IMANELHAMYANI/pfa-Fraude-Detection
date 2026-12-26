import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  PieChart, Pie, Cell, BarChart, Bar,
} from 'recharts'

const axis = { fontSize: 11.5, fill: '#958faa' }
const tip = { contentStyle: { borderRadius: 10, border: '1px solid #e8e4f1', fontSize: 12.5 } }
export const RISK_COLORS = { 'Élevé': '#d3455e', 'Modéré': '#cf8a1c', 'Faible': '#2f9573' }

export function AlertsTrend({ data, height = 260, keys = ['Faible', 'Modéré', 'Élevé'], colors = RISK_COLORS, xKey = 'jour', interval = 'preserveStartEnd' }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid stroke="#f0edf6" vertical={false} />
        <XAxis dataKey={xKey} tick={axis} tickLine={false} axisLine={false} interval={interval} minTickGap={24} />
        <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip {...tip} />
        <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
        {keys.map((k) => (
          <Area key={k} type="monotone" dataKey={k} stackId="1" stroke={colors[k]} fill={colors[k]} fillOpacity={0.18} strokeWidth={2} />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function RiskDonut({ data, height = 220, centerLabel = 'alertes' }) {
  const total = data.reduce((s, d) => s + d.value, 0)
  return (
    <div style={{ position: 'relative' }}>
      <ResponsiveContainer width="100%" height={height}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="86%" paddingAngle={2} stroke="none">
            {data.map((d) => <Cell key={d.name} fill={d.color || RISK_COLORS[d.name]} />)}
          </Pie>
          <Tooltip {...tip} />
        </PieChart>
      </ResponsiveContainer>
      <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', pointerEvents: 'none' }}>
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 26, fontWeight: 700 }}>{total}</div>
          <div className="small muted">{centerLabel}</div>
        </div>
      </div>
      <div className="legend" style={{ justifyContent: 'center' }}>
        {data.map((d) => <span key={d.name}><i style={{ background: d.color || RISK_COLORS[d.name] }} />{d.name} · {d.value}</span>)}
      </div>
    </div>
  )
}

export function HBar({ data, dataKey = 'n', nameKey = 'nom', color = '#6b56c6', height = 230 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 10, bottom: 0 }}>
        <CartesianGrid stroke="#f0edf6" horizontal={false} />
        <XAxis type="number" tick={axis} tickLine={false} axisLine={false} />
        <YAxis type="category" dataKey={nameKey} tick={{ ...axis, fill: '#5f5875' }} width={190} tickLine={false} axisLine={false} />
        <Tooltip {...tip} cursor={{ fill: '#f5f2fb' }} />
        <Bar dataKey={dataKey} fill={color} radius={[0, 6, 6, 0]} barSize={16} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function VBar({ data, bars, xKey, height = 240, stacked = false }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
        <CartesianGrid stroke="#f0edf6" vertical={false} />
        <XAxis dataKey={xKey} tick={axis} tickLine={false} axisLine={false} />
        <YAxis tick={axis} tickLine={false} axisLine={false} />
        <Tooltip {...tip} cursor={{ fill: '#f5f2fb' }} />
        {bars.length > 1 && <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />}
        {bars.map((b) => <Bar key={b.key} dataKey={b.key} name={b.name || b.key} fill={b.color} stackId={stacked ? 's' : undefined} radius={stacked ? 0 : [5, 5, 0, 0]} barSize={stacked ? 22 : 18} />)}
      </BarChart>
    </ResponsiveContainer>
  )
}

export { axis, tip }
