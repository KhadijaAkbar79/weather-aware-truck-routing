import { formatTime } from '../risk'

export default function ForecastSlider({ heat, error, hour, onHour, show, onShow }) {
  return (
    <section className="slider">
      <div className="slider-head">
        <strong>Weather heatmap</strong>
        <label className="small"><input type="checkbox" checked={show} onChange={(e) => onShow(e.target.checked)} /> Show on map</label>
      </div>
      {error && <div className="alert">{error}</div>}
      {!heat && !error && <p className="muted small">Loading 48-hour forecast for the trip corridor…</p>}
      {heat && (
        <>
          <input type="range" min="0" max={heat.frames.length - 1} value={hour}
            onChange={(e) => onHour(Number(e.target.value))} aria-label="Hours after departure" />
          <div className="slider-labels small">
            <span>Departure +{hour} h</span>
            <span>{formatTime(heat.frames[hour].time)}</span>
            <span className="muted">0 – 48 h</span>
          </div>
        </>
      )}
    </section>
  )
}
