import { test, expect } from 'e2e';
import { execFileSync } from 'node:child_process';

function journey(action: string) {
  const output = execFileSync(
    '/usr/bin/arch',
    ['-arm64', '.venv/bin/python',
     '-m', 'backend.security.demo', '--repeat', '1'],
    { encoding: 'utf8' }
  );

  const result = JSON.parse(output);
  const j = result.journeys.find(
    (x: any) => x.action === action
  );

  if (!j) throw new Error('Journey missing');

  expect(j.execution).toBe('executed');
  expect(j.verification).toBe('verified');
  expect(j.persisted).toBe(true);

  return j;
}

test('J1: legitimate incident is created', async () => {
  const j = journey('create_incident');
  expect(j.records.some(
    (r: any) => r.device_id === 'cooling-01'
  )).toBe(true);
});

test('J2: approved containment preserves operations', async () => {
  const j = journey('restrict_remote_access');
  expect(j.records.some(
    (r: any) => r.remote_management === 'restricted'
  )).toBe(true);
  expect(j.local_operation_preserved).toBe(true);
});

test('J3: authorised report is published', async () => {
  const j = journey('publish_report');
  expect(j.records.length).toBe(1);
});

