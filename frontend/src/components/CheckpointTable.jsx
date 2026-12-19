import { memo } from 'react'
import { formatTime, levelColor } from '../risk'

function CheckpointTable({ route, interval, gridDeg }) {
  return (
    <section className="checkpoints">
      <h2>Route {route.id} checkpoints <span className="muted small">(every {interval} mi, weather at the truck's ETA)</span></h2>
      {gridDeg > 0.1 && (
        <p className="muted small">Long trip: weather is read on a {gridDeg}° grid (about {Math.round(gridDeg * 111)} km) to stay within the free forecast API limit.</p>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Mile</th><th>ETA</th><th>Wind (mph)</th><th>Rain (in/hr)</th><th>Snow (in/hr)</th><th>Risk</th><th>Reason</th></tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => (
              <tr key={c.mile}>
                <td>{c.mile}</td>
                <td>{formatTime(c.eta)}</td>
                <td>{c.wind_mph}</td>
                <td>{c.rain_in_hr}</td>
                <td>{c.snow_in_hr}</td>
                <td><span className="badge" style={{ background: levelColor(c.risk_level) }}>{c.risk}</span></td>
                <td className="small">{c.reasons.join(', ') || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export default memo(CheckpointTable)
