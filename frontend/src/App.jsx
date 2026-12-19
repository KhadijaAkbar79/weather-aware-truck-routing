import { useEffect, useMemo, useState } from 'react'
import { planTrip, fetchHeatmap } from './api'
import { buildFrameImages } from './heatmap'
import TripForm from './components/TripForm'
import TripMap from './components/TripMap'
import RouteCards from './components/RouteCards'
import CheckpointTable from './components/CheckpointTable'
import ForecastSlider from './components/ForecastSlider'
import Legend from './components/Legend'

export default function App() {
  const [plan, setPlan] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)
  const [heat, setHeat] = useState(null)
  const [heatError, setHeatError] = useState('')
  const [hour, setHour] = useState(0)
  const [showHeat, setShowHeat] = useState(true)

  async function handleSubmit(form) {
    setLoading(true)
    setError('')
    setHeat(null)
    setHeatError('')
    setHour(0)
    try {
      const result = await planTrip(form)
      setPlan(result)
      setSelected(result.recommended)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  // The heatmap loads after the routes so the main answer appears first.
  useEffect(() => {
    if (!plan) return
    let cancelled = false
    const [[south, west], [north, east]] = plan.corridor
    fetchHeatmap({ departure: plan.departure, load_lb: plan.load_lb, south, west, north, east })
      .then((data) => { if (!cancelled) setHeat({ ...data, images: buildFrameImages(data) }) })
      .catch((e) => { if (!cancelled) setHeatError(e.message) })
    return () => { cancelled = true }
  }, [plan])

  const route = useMemo(() => plan?.routes.find((r) => r.id === selected), [plan, selected])

  return (
    <div className="app">
      <header className="topbar">
        <h1>Weather-Aware Truck Routing</h1>
        <p>Compare three routes by weather risk along the way, based on when the truck reaches each point.</p>
      </header>

      <div className="layout">
        <aside className="panel">
          <TripForm onSubmit={handleSubmit} loading={loading} />
          {error && <div className="alert" role="alert">{error}</div>}
          {plan && (
            <RouteCards plan={plan} selected={selected} onSelect={setSelected} />
          )}
        </aside>

        <main className="main">
          <div className="map-wrap">
            <TripMap
              plan={plan}
              selected={selected}
              onSelect={setSelected}
              heatImage={showHeat && heat ? heat.images[hour] : null}
              heat={heat}
            />
            {loading && <div className="map-overlay">Finding routes and forecasts…</div>}
            {!plan && !loading && (
              <div className="map-overlay subtle">Enter a trip to see routes, checkpoints and weather risk.</div>
            )}
            <Legend />
          </div>
          {plan && (
            <ForecastSlider
              heat={heat}
              error={heatError}
              hour={hour}
              onHour={setHour}
              show={showHeat}
              onShow={setShowHeat}
            />
          )}
          {route && <CheckpointTable route={route} interval={plan.interval_mi} gridDeg={plan.weather_grid_deg} />}
        </main>
      </div>
    </div>
  )
}
