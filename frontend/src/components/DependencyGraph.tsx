import { SYSTEM_LABEL } from '../lib/format'
import type { Dependencies } from '../types/api'

/** Hub-and-spoke dependency map from GET /api/dependencies, with the target highlighted. */
export function DependencyGraph({ graph, targetId }: { graph: Dependencies; targetId?: string }) {
  const indegree = new Map<string, number>()
  for (const e of graph.edges) indegree.set(e.target, (indegree.get(e.target) ?? 0) + 1)
  const hubId = [...indegree.entries()].sort((a, b) => b[1] - a[1])[0]?.[0]
  const hub = graph.nodes.find((n) => n.id === hubId)
  const others = graph.nodes.filter((n) => n.id !== hubId)
  const cx = 180
  const cy = 115
  const positions = others.map((n, i) => {
    const angle = -Math.PI / 2 + Math.PI / others.length + (2 * Math.PI * i) / Math.max(others.length, 1)
    return { node: n, x: cx + Math.cos(angle) * 125, y: cy + Math.sin(angle) * 85 }
  })
  const dependents = graph.edges.filter((e) => e.target === targetId).map((e) => e.source)
  const target = graph.nodes.find((n) => n.id === targetId)
  const label = (id: string) => {
    const n = graph.nodes.find((x) => x.id === id)
    return n ? SYSTEM_LABEL[n.type] : id
  }
  const desc = hub
    ? `${label(hub.id)} in the centre with ${others.map((n) => label(n.id)).join(', ')} depending on it.${
        target ? ` ${label(target.id)} is the target and has ${dependents.length || 'no'} dependent${dependents.length === 1 ? '' : 's'}.` : ''
      }`
    : 'No dependencies recorded.'

  return (
    <>
      <svg viewBox="0 0 360 235" width="100%" className="block py-1.5" role="img" aria-label={desc}>
        <g className="stroke-ink" strokeWidth={1}>
          {graph.edges.map((e) => {
            const a = e.source === hubId ? { x: cx, y: cy } : positions.find((p) => p.node.id === e.source)
            const b = e.target === hubId ? { x: cx, y: cy } : positions.find((p) => p.node.id === e.target)
            return a && b ? <line key={`${e.source}-${e.target}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} /> : null
          })}
        </g>
        {hub && (
          <g>
            <rect rx={5} x={cx - 50} y={cy - 15} width={100} height={30} className={hub.id === targetId ? 'fill-alert stroke-ink' : 'fill-ink'} strokeWidth={2} />
            <text x={cx} y={cy + 5} textAnchor="middle" className={`font-sans text-[12px] font-bold ${hub.id === targetId ? 'fill-ink' : 'fill-white'}`}>
              {label(hub.id)}
            </text>
          </g>
        )}
        {positions.map(({ node, x, y }) => {
          const isTarget = node.id === targetId
          return (
            <g key={node.id}>
              <rect rx={5} x={x - 48} y={y - 15} width={96} height={30} className={isTarget ? 'fill-alert stroke-ink' : 'fill-panel stroke-ink'} strokeWidth={isTarget ? 2 : 1} />
              <text x={x} y={y + 5} textAnchor="middle" className={`fill-ink font-sans text-[12px] ${isTarget ? 'font-bold' : 'font-semibold'}`}>
                {label(node.id)}
              </text>
            </g>
          )
        })}
      </svg>
      <div className="border-t border-divider px-3 py-2 text-[12px] text-ink-2">
        {target
          ? dependents.length
            ? `${label(target.id)} has ${dependents.length} dependent system${dependents.length === 1 ? '' : 's'}: ${dependents.map(label).join(', ')}.`
            : `${label(target.id)} has no dependents.`
          : 'No target selected.'}
        {hub && hub.id !== targetId ? ` Everything else hangs off ${label(hub.id)}.` : ''}
      </div>
    </>
  )
}
