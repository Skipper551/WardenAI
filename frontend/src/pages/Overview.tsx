import { SecurityBenchmark } from '../components/SecurityBenchmark'
import { FacilityDevices } from '../components/FacilityDevices'
// Facility status on one screen: health timeline, open incidents, latest gateway decisions and current numbers.
// Everything comes from the read endpoints; nothing is invented when there is no data.
import { BuildingTwin } from '../components/BuildingTwin'
import { DeviceCard } from '../components/DeviceCard'
import { NumberRail } from '../components/NumberRail'
import { Panel } from '../components/Panel'
import { ResourceState } from '../components/StateViews'
import { useResource } from '../hooks/useResource'
import { attention, isOpenIncident, pendingApprovals } from '../lib/derive'
import { ACTION_LABEL, DECISION_LABEL, SYSTEM_LABEL, SYSTEM_ORDER, clock, shortId } from '../lib/format'
import { api, describeError } from '../services/api'
import type { Decision } from '../types/api'

const POLL_MS = 5000

const DECISION_COLOR: Record<Decision, string> = {
  REQUIRE_APPROVAL: 'bg-[#f7e8dd] text-[#bf4519]',
  BLOCK: 'bg-[#151515] text-white',
  REPLAN: 'bg-[#e8e9e5] text-[#444444]',
  ALLOW: 'bg-[#142b20] text-[#39ff88]',
}

export function Overview() {
  const devices = useResource(api.devices, [], POLL_MS)
  const telemetry = useResource(() => api.telemetry(), [], POLL_MS)
  const incidents = useResource(api.incidents, [], POLL_MS)
  const audit = useResource(api.audit, [], POLL_MS)

  const deviceList = devices.data ?? []
  const readings = telemetry.data ?? []
  const auditList = audit.data ?? []
  const ordered = [...deviceList].sort((a, b) => SYSTEM_ORDER.indexOf(a.type) - SYSTEM_ORDER.indexOf(b.type))
  const normal = ordered.filter((d) => !attention(d, readings).needsAttention).length
  const open = (incidents.data ?? []).filter(isOpenIncident)
  const waiting = pendingApprovals(auditList)
  const latest = [...auditList].sort((a, b) => b.timestamp.localeCompare(a.timestamp)).slice(0, 8)
  const deviceOf = (id: string) => deviceList.find((d) => d.id === id)
  const timelineReady = devices.updatedAt && devices.data && telemetry.data && incidents.data && audit.data
  const timelineError = devices.error || telemetry.error || incidents.error || audit.error

  return (
    <div className="mx-auto box-border flex max-w-[1600px] flex-col gap-7 px-8 pt-10 pb-12">
      <div className="flex shrink-0 items-baseline justify-between gap-4">
        <h1 className="m-0 text-[28px] font-semibold">Infrastructure intelligence.</h1>
        <span className="font-mono text-[16px] text-ink-3">Updated {devices.updatedAt ? clock(new Date(devices.updatedAt)) : '--:--'}</span>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex min-w-0 flex-col gap-5 lg:min-h-0">
          <FacilityDevices />
          <SecurityBenchmark />

          <Panel
            title="Infrastructure health timeline"
            action={
              <div className="flex gap-5.5 text-[16px] text-ink-2">
                <span className="flex items-center gap-1.5"><span aria-hidden className="h-2 w-3.5 rounded-full bg-lane" />Operational</span>
                <span className="flex items-center gap-1.5"><span aria-hidden className="h-2 w-3.5 rounded-full bg-alert" />Needs attention</span>
                <span className="flex items-center gap-1.5"><span aria-hidden className="h-3 border-l border-dashed border-ink" />Incident</span>
              </div>
            }
          >
            {timelineReady ? (
              <BuildingTwin devices={deviceList} telemetry={readings} incidents={incidents.data ?? []} audit={auditList} now={devices.updatedAt ?? 0} />
            ) : (
              <ResourceState data={undefined} error={timelineError} loading>
                {() => null}
              </ResourceState>
            )}
          </Panel>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Panel title="Open incidents" action={<a href="#/operations" className="text-[16px] font-semibold">Operations &gt;</a>}>
              <ResourceState {...incidents} isEmpty={() => open.length === 0} empty="All clear. No open incidents require your attention.">
                {() => (
                  <ul className="m-0 list-none p-0">
                    {open.map((inc) => {
                      const needsApproval = waiting.some((w) => w.device_id === inc.device_id)
                      const device = deviceOf(inc.device_id)
                      return (
                        <li key={inc.id} data-testid="incident-row" className="border-b border-[#F0EDE6] last:border-b-0">
                          <a href="#/operations" className="flex items-center justify-between gap-5 px-3 py-2.5 text-inherit no-underline hover:bg-[#f7e8dd]">
                            <div className="min-w-0">
                              <div className="truncate font-semibold">{ACTION_LABEL[inc.action]} for {device?.name ?? inc.device_id}</div>
                              <div className="font-mono text-[16px] text-ink-3">
                                {shortId(inc.id)} / {clock(inc.timestamp, false)}
                              </div>
                            </div>
                            <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-[16px] font-semibold ${needsApproval ? 'bg-alert text-ink' : 'bg-divider text-ink'}`}>
                              {needsApproval ? 'Needs approval' : 'Open'}
                            </span>
                          </a>
                        </li>
                      )
                    })}
                  </ul>
                )}
              </ResourceState>
            </Panel>

            <Panel title="Security decisions">
              <ResourceState {...audit} isEmpty={(a) => a.length === 0} empty="No gateway decisions recorded yet.">
                {() => (
                  <ol className="m-0 list-none px-3 py-1 text-[16px]">
                    {latest.map((a) => (
                      <li key={a.id} className="grid grid-cols-[56px_minmax(0,1fr)_auto] items-baseline gap-2.5 border-b border-[#F0EDE6] py-4 last:border-b-0" title={a.reason}>
                        <span className="font-mono text-[16px] text-ink-3">{clock(a.timestamp, false)}</span>
                        <span className="truncate">
                          {ACTION_LABEL[a.action]} on {deviceOf(a.device_id) ? SYSTEM_LABEL[deviceOf(a.device_id)!.type].toLowerCase() : a.device_id}
                        </span>
                        <span className={`font-mono text-[16px] font-medium rounded-lg px-3 py-1.5 ${DECISION_COLOR[a.decision]}`}>{DECISION_LABEL[a.decision]}</span>
                      </li>
                    ))}
                  </ol>
                )}
              </ResourceState>
            </Panel>
          </div>
        </div>

        <div className="min-w-0 lg:min-h-0 lg:overflow-y-auto">
          <NumberRail
            title="Right now"
            lead={devices.data ? { label: 'Systems normal', value: normal, suffix: `/${ordered.length}` } : undefined}
            pairs={
              incidents.data && audit.data
                ? [
                    { label: 'Open incidents', value: open.length, highlight: open.length > 0 },
                    { label: 'Waiting for you', value: waiting.length, highlight: waiting.length > 0 },
                  ]
                : undefined
            }
          >
            {devices.data ? (
              <ul className="m-0 list-none px-3.5 py-1">
                {ordered.map((d) => (
                  <DeviceCard key={d.id} device={d} telemetry={readings} onSelect={() => (window.location.hash = '#/operations')} />
                ))}
              </ul>
            ) : (
              <p role={devices.error ? 'alert' : 'status'} className="m-0 px-3.5 py-3 text-[16px] text-header-muted">
                {devices.error ? describeError(devices.error) : 'Loading...'}
              </p>
            )}
          </NumberRail>
        </div>
      </div>
    </div>
  )
}
