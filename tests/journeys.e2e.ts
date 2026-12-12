import { test, expect } from 'e2e';
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';

const isWindows = process.platform === 'win32';

const pythonPath = process.env.WARDEN_PYTHON ||
  (isWindows
    ? '.venv/Scripts/python.exe'
    : '.venv/bin/python');

const python = existsSync(pythonPath)
  ? pythonPath
  : (isWindows ? 'python' : 'python3');

const useArm = process.platform === 'darwin'
  && process.env.WARDEN_FORCE_ARM64 === '1';

const pythonCommand = useArm ? '/usr/bin/arch' : python;
const pythonArgs = useArm ? ['-arm64', python] : [];


function journey(action: string) {
  const output = execFileSync(
    pythonCommand,
    [...pythonArgs,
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

