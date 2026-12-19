import { LEVEL_RGB } from './risk'

// Turns one forecast frame (a grid of risk levels) into a small image. The
// browser scales it up with smoothing, which gives a soft heatmap without
// drawing hundreds of map layers. All 49 frames are built once, so moving
// the slider only swaps an image URL.
export function buildFrameImages(heat) {
  const lats = [...new Set(heat.frames[0].cells.map((c) => c[0]))].sort((a, b) => b - a)
  const lons = [...new Set(heat.frames[0].cells.map((c) => c[1]))].sort((a, b) => a - b)
  const canvas = document.createElement('canvas')
  canvas.width = lons.length
  canvas.height = lats.length
  const ctx = canvas.getContext('2d')
  return heat.frames.map((frame) => {
    const img = ctx.createImageData(lons.length, lats.length)
    for (const [lat, lon, level] of frame.cells) {
      const x = lons.indexOf(lon)
      const y = lats.indexOf(lat)
      const i = (y * lons.length + x) * 4
      const [r, g, b] = LEVEL_RGB[level]
      img.data[i] = r
      img.data[i + 1] = g
      img.data[i + 2] = b
      // Low risk is almost transparent so the base map stays readable.
      img.data[i + 3] = level === 0 ? 40 : 110 + level * 30
    }
    ctx.putImageData(img, 0, 0)
    return canvas.toDataURL()
  })
}

// Image corners are cell centres, so extend the bounds by half a cell.
export function imageBounds(heat) {
  const [[s, w], [n, e]] = heat.bounds
  const [dLat, dLon] = heat.step
  return [[s - dLat / 2, w - dLon / 2], [n + dLat / 2, e + dLon / 2]]
}
