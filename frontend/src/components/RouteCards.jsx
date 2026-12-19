import { memo } from 'react'
import { LEVELS, ROUTE_COLORS, formatDuration, formatTime, levelColor } from '../risk'

function RiskBar({ miles, total }) {
  return (
    <div className="riskbar" aria-label="Miles by risk level">
      {LEVELS.map((name, i) =>
        miles[name] > 0 ? (
          <span key={name} style={{ width: `${(miles[name] / total) * 100}%`, background: levelColor(i) }}
            title={`${name}: ${miles[name]} mi`} />
        ) : null,
      )}
    </div>
  )
}

function RouteCards({ plan, selected, onSelect }) {
  return (
    <section className="routes">
      <h2>Routes</h2>
      <p className="muted small">
        {plan.origin.name.split(',').slice(0, 2).join(',')} → {plan.destination.name.split(',').slice(0, 2).join(',')}
      </p>
      {plan.routes.map((r) => {
        const s = r.summary
        const best = r.id === plan.recommended
        return (
          <button key={r.id} type="button" className={`route-card ${selected === r.id ? 'selected' : ''}`}
            onClick={() => onSelect(r.id)} style={{ borderLeftColor: ROUTE_COLORS[r.id] }}>
            <div className="route-head">
              <strong>Route {r.id}</strong>
              {best && <span className="badge best">Recommended</span>}
              <span className="badge" style={{ background: levelColor(LEVELS.indexOf(s.worst)) }}>Worst: {s.worst}</span>
            </div>
            <div className="route-stats">
              <span>{s.distance_mi} mi</span>
              <span>{formatDuration(s.duration_s)}</span>
              <span>Arrive {formatTime(s.arrival)}</span>
            </div>
            <RiskBar miles={s.miles_by_level} total={s.distance_mi} />
            <div className="route-levels small">
              <span>Severe {s.miles_by_level.Severe} mi</span>
              <span>High {s.miles_by_level.High} mi</span>
              {s.miles_by_level['No Travel'] > 0 && <span className="danger">No Travel {s.miles_by_level['No Travel']} mi</span>}
              <span>Avg risk {s.avg_risk.toFixed(2)}</span>
            </div>
          </button>
        )
      })}
      <div className="why">
        <strong>Why Route {plan.recommended}?</strong>
        <ul>{plan.why.map((w) => <li key={w}>{w}</li>)}</ul>
        <p className="muted small">Ranking: fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.</p>
      </div>
    </section>
  )
}

export default memo(RouteCards)
