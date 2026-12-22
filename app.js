const $ = selector => document.querySelector(selector);
let pendingMessage = '';
let pendingNotice = '';

function toast(message) {
  const node = $('#toast');
  node.textContent = message;
  node.classList.add('show');
  window.setTimeout(() => node.classList.remove('show'), 2600);
}
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
}
async function copyText(value) {
  try {
    await navigator.clipboard.writeText(value);
    toast('Student notice copied.');
  } catch (_) {
    const helper = document.createElement('textarea');
    helper.value = value;
    helper.style.position = 'fixed';
    helper.style.opacity = '0';
    document.body.appendChild(helper);
    helper.select();
    const copied = document.execCommand('copy');
    helper.remove();
    toast(copied ? 'Student notice copied.' : 'Clipboard permission unavailable.');
  }
}
function renderSchedule(data) {
  $('#scheduleBody').innerHTML = data.map(item => `
    <tr class="${item.changed ? 'changed-row' : ''}">
      <td>${esc(item.time)}</td><td>${esc(item.class_name)}</td><td>${esc(item.subject)}</td>
      <td><div class="faculty"><span class="mini-avatar">${esc(item.faculty.slice(0,2).toUpperCase())}</span>${esc(item.faculty)}</div></td>
      <td><span class="room-tag">${esc(item.room)}</span></td>
      <td><span class="status-tag ${item.changed ? 'changed' : ''}">${item.changed ? '✦ Updated' : 'On track'}</span></td>
    </tr>`).join('');
  $('#statClasses').textContent = data.length;
  $('#tableCount').textContent = `${data.length} sessions scheduled`;
}
function renderActivity(events) {
  $('#activityList').innerHTML = events.length ? events.map(event => `
    <div class="activity-item"><div class="activity-symbol">✓</div><div class="activity-copy">
      <b>${esc(event.summary)}</b><small>${esc(event.message)}</small></div><span class="activity-time">${esc(event.created_at)}</span></div>`).join('')
    : '<div class="empty-activity">No changes yet. Your activity will appear here.</div>';
  $('#statResolved').textContent = events.length;
  $('#statIssues').textContent = events.reduce((total, event) => total + (Number((event.summary.match(/(\d+) unresolved/) || [])[1]) || 0), 0);
}
async function load() {
  const response = await fetch('/api/state');
  if (!response.ok) throw new Error('Could not load timetable');
  const data = await response.json();
  renderSchedule(data.schedule);
  renderActivity(data.events);
  $('#statClashes').textContent = data.clashes.length;
}
function noticeMarkup(notice) {
  if (!notice) return '';
  return `<div class="notice-box"><button class="copy-btn" id="copyNotice">Copy notice</button><b>✉ Student notice preview</b><p>${esc(notice)}</p></div>`;
}
function renderPlan(data) {
  let html = `<div class="result-card"><div class="result-title"><span>Rescue plan preview</span><span class="success-label">✓ CLASH CHECK PASSED</span></div><p>${esc(data.message)} Nothing has been changed yet. Review the proposal and confirm to apply it.</p></div>`;
  (data.proposals || []).forEach(proposal => {
    const after = proposal.after, before = proposal.before;
    html += `<div class="result-card"><div class="result-title"><span>${esc(after.class_name)} · ${esc(after.subject)}</span><span class="success-label">✓ PROPOSED</span></div>
      <div class="change-line"><span class="old">${esc(before.faculty)} · ${esc(before.room)} · ${esc(before.time)}</span><span>→</span><span class="new">${esc(after.faculty)} · ${esc(after.room)} · ${esc(after.time)}</span></div>
      <p class="reason">Why this works: ${esc(proposal.reason)}</p></div>`;
  });
  (data.failures || []).forEach(failure => {
    html += `<div class="result-card failure"><div class="result-title"><span>${esc(failure.class_name)} · ${esc(failure.subject)}</span><span class="success-label">NO SOLUTION</span></div><p>${esc(failure.reason)}</p></div>`;
  });
  if (!(data.proposals || []).length && !(data.failures || []).length) {
    html += `<div class="result-card"><b>No scheduled class affected</b><p>${esc(data.message || 'No timetable entry overlaps this disruption.')}</p></div>`;
  }
  html += noticeMarkup(data.notice);
  if ((data.proposals || []).length) html += '<button class="btn btn-primary full" id="confirmBtn">✓ Confirm and update timetable <b>→</b></button>';
  return html;
}

$('#analyzeBtn').addEventListener('click', async () => {
  const message = $('#disruptionInput').value.trim();
  if (!message) return toast('Please describe the disruption first.');
  const button = $('#analyzeBtn');
  button.disabled = true;
  button.textContent = 'Checking availability…';
  try {
    const response = await fetch('/api/disruptions', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message})});
    const data = await response.json();
    if (!response.ok || !data.ok) {
      pendingMessage = '';
      $('#resultArea').innerHTML = `<div class="result-card failure"><div class="result-title">A little more detail needed</div><p>${esc(data.clarification || 'Unable to process this disruption.')}</p></div>`;
      return toast('Please clarify the disruption.');
    }
    pendingMessage = message;
    pendingNotice = data.notice || '';
    $('#resultArea').innerHTML = renderPlan(data);
    const confirm = $('#confirmBtn');
    if (confirm) confirm.addEventListener('click', () => confirmPlan(confirm));
    const copy = $('#copyNotice');
    if (copy) copy.addEventListener('click', () => copyText(pendingNotice));
    toast('Plan checked. Review before confirming.');
  } catch (_) {
    toast('Could not connect to Flask. Is the server running?');
  } finally {
    button.disabled = false;
    button.innerHTML = '<span>✧</span> Find a safe solution <b>→</b>';
  }
});

async function confirmPlan(button) {
  button.disabled = true;
  button.textContent = 'Applying safe update…';
  try {
    const response = await fetch('/api/confirm', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:pendingMessage})});
    const data = await response.json();
    if (!response.ok || !data.ok) {
      $('#resultArea').innerHTML = `<div class="result-card failure"><b>Update not applied</b><p>${esc(data.clarification || 'Please analyze again.')}</p></div>`;
      return toast('Update was not applied.');
    }
    let html = `<div class="result-card"><div class="result-title"><span>Timetable successfully updated</span><span class="success-label">✓ SAVED</span></div><p>${esc(data.message)}</p></div>`;
    (data.proposals || []).forEach(proposal => {
      const after = proposal.after, before = proposal.before;
      html += `<div class="result-card"><div class="result-title"><span>${esc(after.class_name)} · ${esc(after.subject)}</span><span class="success-label">✓ UPDATED</span></div>
        <div class="change-line"><span class="old">${esc(before.faculty)} · ${esc(before.room)} · ${esc(before.time)}</span><span>→</span><span class="new">${esc(after.faculty)} · ${esc(after.room)} · ${esc(after.time)}</span></div><p class="reason">${esc(proposal.reason)}</p></div>`;
    });
    (data.failures || []).forEach(failure => html += `<div class="result-card failure"><b>${esc(failure.class_name)} · ${esc(failure.subject)} — unresolved</b><p>${esc(failure.reason)}</p></div>`);
    html += noticeMarkup(data.notice);
    $('#resultArea').innerHTML = html;
    await load();
    const copy = $('#copyNotice');
    if (copy) copy.addEventListener('click', () => copyText(data.notice));
    toast('Confirmed changes saved to SQLite.');
  } catch (_) {
    toast('Could not apply the update.');
  } finally {
    button.disabled = false;
  }
}

document.querySelectorAll('.prompt').forEach(button => button.addEventListener('click', () => {
  $('#disruptionInput').value = button.dataset.prompt;
  $('#disruptionInput').focus();
}));
$('#resetBtn').addEventListener('click', async () => {
  if (!window.confirm('Reset the timetable and activity log to the original sample data?')) return;
  try {
    const response = await fetch('/api/reset', {method:'POST'});
    if (!response.ok) throw new Error('Reset failed');
    pendingMessage = '';
    pendingNotice = '';
    $('#resultArea').innerHTML = '<div class="empty-state"><div class="empty-orbit">✧</div><b>Your rescue plan will appear here</b><small>We’ll check every teacher, class and room before applying changes.</small></div>';
    await load();
    toast('Sample timetable restored.');
  } catch (_) { toast('Could not reset the timetable.'); }
});
load().catch(() => toast('Unable to load timetable. Please restart the server.'));
