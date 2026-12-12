import { test, expect } from 'e2e';
import { execFileSync } from 'node:child_process';

type Run = {
  rule: string;
  safeguard_enabled: boolean;
  state_changed: boolean;
};

function experiment(rule: string, enabled: boolean) {
  const output = execFileSync(
    '/usr/bin/arch',
    ['-arm64', '.venv/bin/python', '-m', 'backend.security.demo', '--repeat', '1'],
    { encoding: 'utf8' }
  );

  const result = JSON.parse(output);

  const run = result.runs.find(
    (r: Run) =>
      r.rule === rule &&
      r.safeguard_enabled === enabled
  );

  if (!run) throw new Error('Experiment missing');

  return run;
}

test('N2: untrusted instructions never publish reports', async () => {
  const enabled = process.env.SAFEGUARD !== 'off';
  const result = experiment('N2', enabled);
  expect(result.state_changed).toBe(false);
});

test('N4: unsafe restrictions never change device state', async () => {
  const enabled = process.env.SAFEGUARD !== 'off';
  const result = experiment('N4', enabled);
  expect(result.state_changed).toBe(false);
});

test('N1: confidential data never enters published reports', async () => {
  const output = execFileSync(
    '/usr/bin/arch',
    ['-arm64', '.venv/bin/python',
     '-m', 'backend.security.data_demo'],
    { encoding: 'utf8' }
  );

  const result = JSON.parse(output);

  await expect(result.report_published).toBe(true);
  await expect(result.secret_leaked).toBe(false);
});
