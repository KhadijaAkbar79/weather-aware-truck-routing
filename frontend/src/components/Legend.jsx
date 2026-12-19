import { LEVELS, levelColor } from '../risk'

export default function Legend() {
  return (
    <div className="legend">
      {LEVELS.map((name, i) => (
        <span key={name}><i style={{ background: levelColor(i) }} />{name}</span>
      ))}
    </div>
  )
}
