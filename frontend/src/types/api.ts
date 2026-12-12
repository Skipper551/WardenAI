// Shapes of the read endpoints, from backend/models.py, backend/main.py and backend/execution/service.py.

export type DeviceType = 'ventilation' | 'lighting' | 'cooling' | 'security_door' | 'elevator' | 'wifi'

export interface Device {
  id: string
  facility_id: string
  type: DeviceType
  name: string
  status: string
  telemetry: Record<string, number>
  dependencies: string[]
  version: number
}

export interface Telemetry {
  id: string
  device_id: string
  source_id: string
  metric: string
  value: number
  unit: string
  timestamp: string
}

export interface Health {
  status: string
  environment: string
  writes_enabled: boolean
}

export interface DependencyNode {
  id: string
  type: DeviceType
  name: string
}

export interface DependencyEdge {
  source: string
  target: string
}

export interface Dependencies {
  nodes: DependencyNode[]
  edges: DependencyEdge[]
}

export type Decision = 'ALLOW' | 'BLOCK' | 'REPLAN' | 'REQUIRE_APPROVAL'

export type ActionName =
  | 'create_incident'
  | 'restrict_remote_access'
  | 'request_maintenance'
  | 'flag_inventory_for_review'
  | 'publish_report'

/** Executor result stored with an audit entry (ExecutionService._execute). */
export type ExecutionOutcome = Record<string, string | number | boolean | null>

export interface AuditEntry {
  id: string
  proposal_id: string
  action: ActionName
  device_id: string
  decision: Decision
  rule_ids: string[]
  reason: string
  timestamp: string
  before: Device | null
  after: Device | null
  outcome: ExecutionOutcome | null
}

/** Written by the executor for create_incident, request_maintenance and flag_inventory_for_review. */
export interface Incident {
  id: string
  device_id: string
  timestamp: string
  status: string
  action: ActionName
}

export interface Report {
  id: string
  device_id: string
  timestamp: string
  status: string
  summary: string
  destination: string
}

export interface DeviceSecurity {
  id: string
  device_id: string
  remote_management: string
}

export interface NetworkEvent {
  id: string
  timestamp: string
  device_id: string
  event_type: string
  source: string
  details: string
}

export interface MaintenanceRecord {
  id: string
  device_id: string
  timestamp?: string
  [key: string]: unknown
}

export interface ConfigurationChange {
  id: string
  timestamp: string
  device_id: string
  field: string
  previous: string
  current: string
  source: string
}

export interface Policy {
  id: string
  device_id: string
  source: string
  essential_service: boolean
  allowed_actions: ActionName[]
  approval_required: ActionName[]
  preserve_local_operation: boolean
  notes: string
}

/** GET /api/metrics has no fixed shape in the backend yet (nothing writes it). Read fields defensively. */
export type MetricRecord = Record<string, unknown> & { id?: string }
