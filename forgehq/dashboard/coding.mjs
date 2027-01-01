const el = id => document.getElementById(id);
try { el('session').value = sessionStorage.getItem('forgehq-session') || ''; } catch {}
let proposal;
async function call(url, body) {
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json', Authorization:'Bearer ' + el('session').value}, body:JSON.stringify(body)});
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Check the form fields');
  return result;
}
async function busy(action) {
  document.querySelectorAll('button').forEach(b => b.disabled = true);
  try { await action(); } catch (error) { el('status').textContent = error.message; }
  finally { document.querySelectorAll('button').forEach(b => b.disabled = false); }
}
el('coding-form').onsubmit = event => {
  event.preventDefault();
  busy(async () => {
    el('review').hidden = true;
    el('status').textContent = 'Generating a proposal. Your file is unchanged.';
    proposal = await call('/coding/proposals', Object.fromEntries(new FormData(event.target)));
    el('diff').textContent = proposal.diff || 'No changes proposed.';
    el('review').hidden = !proposal.diff;
    el('status').textContent = 'Review the diff before approving.';
  });
};
for (const decision of ['approve', 'reject']) el(decision).onclick = () => busy(async () => {
  const result = await call('/coding/proposals/' + proposal.id, {approve:decision === 'approve'});
  el('status').textContent = result.status;
  el('review').hidden = true;
});
