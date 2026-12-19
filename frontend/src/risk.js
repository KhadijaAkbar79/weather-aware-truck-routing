export const LEVELS = ['Low', 'Moderate', 'High', 'Severe', 'No Travel']

// One colour per risk level, used for checkpoints, badges and the heatmap.
export const LEVEL_RGB = [
  [34, 160, 90],   // Low - green
  [234, 196, 53],  // Moderate - yellow
  [240, 128, 40],  // High - orange
  [214, 40, 40],   // Severe - red
  [110, 30, 140],  // No Travel - purple
]

export const levelColor = (level) => `rgb(${LEVEL_RGB[level].join(',')})`

export const ROUTE_COLORS = { A: '#2563eb', B: '#0891b2', C: '#7c3aed' }

export function formatDuration(seconds) {
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return h ? `${h} h ${m} min` : `${m} min`
}

export function formatTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  })
}
