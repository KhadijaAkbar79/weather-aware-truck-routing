import { Fragment, memo, useEffect } from 'react'
import { CircleMarker, ImageOverlay, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import { ROUTE_COLORS, formatDuration, formatTime, levelColor } from '../risk'
import { imageBounds } from '../heatmap'

const pin = (label) => L.divIcon({ className: 'pin', html: `<span>${label}</span>`, iconSize: [26, 26], iconAnchor: [13, 13] })

function FitBounds({ plan }) {
  const map = useMap()
  useEffect(() => {
    if (!plan) return
    const pts = plan.routes.flatMap((r) => r.geometry)
    map.fitBounds(L.latLngBounds(pts), { padding: [30, 30] })
  }, [plan, map])
  return null
}

function RouteSummary({ route, recommended }) {
  const s = route.summary
  return (
    <div className="map-summary">
      <strong>Route {route.id}{recommended ? ' ★ recommended' : ''}</strong><br />
      {s.distance_mi} mi · {formatDuration(s.duration_s)} · arrive {formatTime(s.arrival)}<br />
      Worst: {s.worst} · Severe {s.miles_by_level.Severe} mi · High {s.miles_by_level.High} mi
      {s.miles_by_level['No Travel'] > 0 && <> · No Travel {s.miles_by_level['No Travel']} mi</>}
    </div>
  )
}

// Routes, checkpoints and labels only change with a new plan or a new
// selection, so they are memoised and the forecast slider never redraws them.
const RouteLayers = memo(function RouteLayers({ plan, selected, onSelect }) {
  if (!plan) return null
  const ordered = [...plan.routes.filter((r) => r.id !== selected), ...plan.routes.filter((r) => r.id === selected)]
  return (
    <>
      {ordered.map((r) => {
        const active = r.id === selected
        const mid = r.geometry[Math.floor(r.geometry.length / 2)]
        return (
          <Fragment key={r.id}>
            <Polyline positions={r.geometry}
              pathOptions={{ color: ROUTE_COLORS[r.id], weight: active ? 6 : 4, opacity: active ? 0.95 : 0.5 }}
              eventHandlers={{ click: () => onSelect(r.id) }}>
              <Tooltip sticky><RouteSummary route={r} recommended={r.id === plan.recommended} /></Tooltip>
            </Polyline>
            {r.checkpoints.map((c) => (
              <CircleMarker key={c.mile} center={[c.lat, c.lon]} radius={active ? 6 : 4}
                pathOptions={{ color: '#fff', weight: active ? 1.5 : 1, fillColor: levelColor(c.risk_level), fillOpacity: active ? 1 : 0.7 }}
                eventHandlers={{ click: () => onSelect(r.id) }}>
                <Popup>
                  <strong>Route {r.id} · mile {c.mile} · {c.risk}</strong><br />
                  ETA {formatTime(c.eta)}<br />
                  Wind {c.wind_mph} mph · Rain {c.rain_in_hr} in/hr · Snow {c.snow_in_hr} in/hr
                  {c.reasons.length > 0 && <><br />{c.reasons.join(', ')}</>}
                </Popup>
              </CircleMarker>
            ))}
            <Marker position={mid} icon={pin(r.id)} eventHandlers={{ click: () => onSelect(r.id) }}
              zIndexOffset={active ? 500 : 0}>
              <Tooltip direction="top" offset={[0, -12]}><RouteSummary route={r} recommended={r.id === plan.recommended} /></Tooltip>
            </Marker>
          </Fragment>
        )
      })}
      <Marker position={[plan.origin.lat, plan.origin.lon]} icon={pin('▶')}><Tooltip>Origin: {plan.origin.name}</Tooltip></Marker>
      <Marker position={[plan.destination.lat, plan.destination.lon]} icon={pin('■')}><Tooltip>Destination: {plan.destination.name}</Tooltip></Marker>
    </>
  )
})

export default function TripMap({ plan, selected, onSelect, heat, heatImage }) {
  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} preferCanvas className="map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {heat && heatImage && <ImageOverlay url={heatImage} bounds={imageBounds(heat)} opacity={0.75} className="heat" />}
      <FitBounds plan={plan} />
      <RouteLayers plan={plan} selected={selected} onSelect={onSelect} />
    </MapContainer>
  )
}
