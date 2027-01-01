const el = id => document.getElementById(id);
try { el('session').value = sessionStorage.getItem('forgehq-session') || ''; } catch {}
let proposal;
el('load-recovery').onclick = () => busy(async () => {
  const response = await fetch('/coding/recovery', {headers: {Authorization: 'Bearer ' + el('session').value}});
  if (!response.ok) throw new Error('Connect your local session first');
  const reviews = await response.json();
  el('recoveries').replaceChildren();
  for (const review of reviews) {
    const block = document.createElement('section');
    const diff = document.createElement('pre');
    diff.textContent = review.diff;
    block.append(diff);
    for (const approve of [false, true]) {
      const button = document.createElement('button');
      button.textContent = approve ? 'Approve recovery and complete' : 'Restore originals';
      button.onclick = () => busy(async () => {
        const result = await call('/coding/proposals/' + review.id + '/recover', {approve});
        el('status').textContent = result.status;
        block.remove();
      });
      block.append(button);
    }
    el('recoveries').append(block);
  }
  el('status').textContent = reviews.length ? 'Review interrupted changes below. Office tasks must be recovered from the office dashboard.' : 'No interrupted changes found.';
});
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
