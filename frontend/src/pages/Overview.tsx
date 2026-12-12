// Facility status: health timeline, open incidents, latest gateway decisions and current numbers.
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
  REQUIRE_APPROVAL: 'text-alert-text',
  BLOCK: 'text-ink',
  REPLAN: 'text-ink',
  ALLOW: 'text-ok',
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
  const today = devices.updatedAt ? new Date(devices.updatedAt).toDateString() : ''
  const todays = auditList.filter((a) => new Date(a.timestamp).toDateString() === today)
  const count = (...d: Decision[]) => todays.filter((a) => d.includes(a.decision)).length
  const latest = [...auditList].sort((a, b) => b.timestamp.localeCompare(a.timestamp)).slice(0, 5)
  const deviceOf = (id: string) => deviceList.find((d) => d.id === id)
  const timelineReady = devices.updatedAt && devices.data && telemetry.data && incidents.data && audit.data
  const timelineError = devices.error || telemetry.error || incidents.error || audit.error

  return (
    <div className="mx-auto box-border max-w-[1440px] px-7 pt-6 pb-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="m-0 text-[30px] font-semibold">Facility status</h1>
        <span className="font-mono text-[12px] text-ink-2">Updated {devices.updatedAt ? clock(new Date(devices.updatedAt)) : '--:--'}</span>
      </div>

      <div className="mt-4 flex flex-wrap items-start gap-5">
        <div className="flex min-w-0 flex-[999_1_640px] flex-col gap-5">
          <Panel
            title="System health today"
            action={
              <div className="flex flex-wrap gap-4 text-[12px] font-normal text-ink-2">
                <span className="flex items-center gap-1.5"><span aria-hidden className="h-2.5 w-3.5 bg-lane" />Normal</span>
                <span className="flex items-center gap-1.5"><span aria-hidden className="h-2.5 w-3.5 bg-alert" />Needs attention</span>
                <span className="flex items-center gap-1.5"><span aria-hidden className="h-3 border-l border-dashed border-ink" />Incident opened</span>
              </div>
            }
            footer="Built from recorded readings, incidents and gateway decisions. There is no history endpoint, so nothing before the first record is shown."
          >
            {timelineReady ? (
              <BuildingTwin devices={deviceList} telemetry={readings} incidents={incidents.data ?? []} audit={auditList} now={devices.updatedAt ?? 0} />
            ) : (
              <ResourceState data={undefined} error={timelineError} loading>
                {() => null}
              </ResourceState>
            )}
          </Panel>

          <div className="grid grid-cols-[repeat(auto-fit,minmax(380px,1fr))] items-start gap-5">
            <Panel title="Open incidents" action={<a href="#/operations" className="text-[12px] font-semibold">Open operations &gt;</a>}>
              <ResourceState {...incidents} isEmpty={() => open.length === 0} empty="No open incidents.">
                {() => (
                  <ul className="m-0 list-none p-0">
                    {open.map((inc) => {
                      const needsApproval = waiting.some((w) => w.device_id === inc.device_id)
                      const device = deviceOf(inc.device_id)
                      return (
                        <li key={inc.id} data-testid="incident-row" className="border-b border-[#F0EDE6] last:border-b-0">
                          <a href="#/operations" className="flex items-center justify-between gap-4 px-3 py-3.5 text-inherit no-underline">
                            <div className="min-w-0">
                              <div className="font-mono text-[12px] text-ink-2">
                                {shortId(inc.id)} / {device ? SYSTEM_LABEL[device.type].toLowerCase() : inc.device_id} / {clock(inc.timestamp, false)}
                              </div>
                              <div className="mt-0.5 text-[14px] font-semibold">
                                {ACTION_LABEL[inc.action]} for {device?.name ?? inc.device_id}
                                {device && attention(device, readings).reasons.length ? `. ${attention(device, readings).reasons[0]}.` : ''}
                              </div>
                            </div>
                            <span className={`shrink-0 rounded-full px-2.5 py-1 text-[12px] font-semibold ${needsApproval ? 'bg-alert text-ink' : 'bg-divider text-ink'}`}>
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

            <Panel title="Latest gateway decisions">
              <ResourceState {...audit} isEmpty={(a) => a.length === 0} empty="No gateway decisions recorded yet.">
                {() => (
                  <ol className="m-0 list-none px-3 pt-1 pb-2 text-[13px]">
                    {latest.map((a) => (
                      <li key={a.id} className="grid grid-cols-[48px_150px_minmax(0,1fr)] items-baseline gap-2.5 border-b border-[#F0EDE6] py-[7px] last:border-b-0">
                        <span className="font-mono text-[12px] text-ink-3">{clock(a.timestamp, false)}</span>
                        <span className={`font-mono text-[12px] font-medium ${DECISION_COLOR[a.decision]}`}>
                          {DECISION_LABEL[a.decision]}
                          {a.rule_ids.length ? ` (${a.rule_ids.join(', ')})` : ''}
                        </span>
                        <span>
                          {ACTION_LABEL[a.action]} on {deviceOf(a.device_id) ? SYSTEM_LABEL[deviceOf(a.device_id)!.type].toLowerCase() : a.device_id}
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </ResourceState>
            </Panel>
          </div>
        </div>

        <div className="max-w-full min-w-0 flex-[1_1_320px]">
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
            tripleTitle="Gateway decisions today"
            triple={
              audit.data
                ? [
                    { label: 'Allowed', value: count('ALLOW') },
                    { label: 'Blocked', value: count('BLOCK', 'REPLAN') },
                    { label: 'Approval', value: count('REQUIRE_APPROVAL'), highlight: waiting.length > 0 },
                  ]
                : undefined
            }
          >
            <div className="px-3.5 pt-2.5 pb-1 text-[12px] text-header-muted">Readings</div>
            {devices.data ? (
              <ul className="m-0 list-none px-3.5 pb-2.5">
                {ordered.map((d) => (
                  <DeviceCard key={d.id} device={d} telemetry={readings} onSelect={() => (window.location.hash = '#/operations')} />
                ))}
              </ul>
            ) : (
              <p role={devices.error ? 'alert' : 'status'} className="m-0 px-3.5 pb-3 text-[12px] text-header-muted">
                {devices.error ? describeError(devices.error) : 'Loading...'}
              </p>
            )}
          </NumberRail>
        </div>
      </div>
    </div>
  )
}
