import test from 'node:test';
import assert from 'node:assert/strict';
import {codingWorkers} from '../forgehq/dashboard/office-workers.mjs';

test('jobs from different folders share the office, active work wins over pending review', () => {
  const jobs = [{model:'codex', status:'reviewing', folder:'a'}, {model:'codex', status:'generating', folder:'b'}, {model:'antigravity', status:'reviewing', folder:'c'}];
  const workers = codingWorkers(jobs);
  assert.equal(workers.length, 2);
  assert.equal(workers.find(w => w.provider === 'Codex').status, 'working');
  assert.equal(workers.find(w => w.provider === 'Antigravity').status, 'reviewing');
  assert.deepEqual(codingWorkers([{model:'codex',status:'finished'}, {model:'codex',status:'failed'}]), []);
});
test('reuse an idle provider employee without overwriting a scheduled task or mutating snapshots', () => {
  const employees = [{id:'a',name:'Coder',provider:'Codex',status:'available'}, {id:'b',provider:'Qwen',status:'working',capability:'research'}];
  const result = codingWorkers([{model:'codex',status:'generating'}, {model:'local',status:'generating'}], employees);
  assert.equal(result.find(w => w.id === 'a').status, 'working');
  assert.equal(result.find(w => w.id === 'b').capability, 'research');
  assert.equal(result.length, 3);
  assert.equal(employees[0].status, 'available');
});
