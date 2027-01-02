export function codingWorkers(jobs, workers = []) {
  const active = new Set(['queued', 'reading', 'generating', 'validating']);
  const result = workers.map(worker => ({...worker}));
  const providers = new Map();
  for (const job of jobs) {
    if (!active.has(job.status) && job.status !== 'reviewing') continue;
    const provider = job.model?.startsWith('codex') ? 'Codex' : job.model?.startsWith('antigravity') ? 'Antigravity' : 'Qwen';
    const status = active.has(job.status) ? 'working' : 'reviewing';
    if (providers.get(provider)?.status === 'working') continue;
    providers.set(provider, {provider, status, label: status === 'working' ? 'Coding · ' + job.status : 'Awaiting approval', capability: 'code'});
  }
  for (const [provider, job] of providers) {
    const employee = result.find(worker => worker.provider === provider && !['working', 'reviewing'].includes(worker.status));
    if (employee) Object.assign(employee, job);
    else result.unshift({id: 'studio-' + provider, name: provider + ' · coding', ...job});
  }
  return result;
}
