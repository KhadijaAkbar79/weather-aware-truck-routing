import { useState } from 'react'

function defaultDeparture() {
  // Next full hour, in the user's local time, formatted for <input type="datetime-local">.
  const d = new Date()
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + 1)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`
}

export default function TripForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState('')
  const [destination, setDestination] = useState('')
  const [departure, setDeparture] = useState(defaultDeparture)
  const [load, setLoad] = useState('')
  const [interval, setInterval] = useState(25)
  const [error, setError] = useState('')

  function submit(e) {
    e.preventDefault()
    const loadNum = Number(load)
    if (!origin.trim() || !destination.trim()) return setError('Enter both origin and destination.')
    if (!departure) return setError('Choose a departure date and time.')
    if (load === '' || !Number.isFinite(loadNum) || loadNum < 0) return setError('Load weight must be 0 or more.')
    const when = new Date(departure)
    if (when < new Date(Date.now() - 60 * 60 * 1000)) return setError('Departure must be now or later.')
    setError('')
    onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      departure: when.toISOString(), // local time -> UTC
      load_lb: loadNum,
      interval_mi: interval,
    })
  }

  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <label>
        Origin
        <input value={origin} onChange={(e) => setOrigin(e.target.value)} placeholder="e.g. Chicago, IL" required />
      </label>
      <label>
        Destination
        <input value={destination} onChange={(e) => setDestination(e.target.value)} placeholder="e.g. Denver, CO" required />
      </label>
      <label>
        Departure (your local time)
        <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
      </label>
      <label>
        Load weight (lb)
        <input type="number" min="0" step="100" value={load} onChange={(e) => setLoad(e.target.value)} placeholder="e.g. 42000" required />
      </label>
      <fieldset className="interval">
        <legend>Weather checkpoint every</legend>
        {[10, 25, 50].map((mi) => (
          <label key={mi} className={interval === mi ? 'chip active' : 'chip'}>
            <input type="radio" name="interval" value={mi} checked={interval === mi} onChange={() => setInterval(mi)} />
            {mi} mi
          </label>
        ))}
      </fieldset>
      {error && <div className="alert" role="alert">{error}</div>}
      <button type="submit" disabled={loading}>{loading ? 'Planning…' : 'Plan trip'}</button>
    </form>
  )
}
