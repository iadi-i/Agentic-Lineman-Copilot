import { $, api, badge, esc, fmtTime, initShell, poll, toast } from './common.js'

initShell('responses.html')

const LEVEL = ['Alert', 'Normal ticket', 'Penalty ticket']
const OUTCOME = { excused: 'reason accepted', penalized: 'penalized', accepted: 'accepted', open: 'asked',
  supervisor_assigned: 'assigned by you', overridden: 'replaced by you', reassigned: 'moved' }
let settings = { response_timeout_seconds: 300, max_declines: 3, penalty_min: 5, penalty_max: 10 }

api.responseSettings().then((s) => {
  settings = s
  const mins = Math.max(1, Math.round(s.response_timeout_seconds / 60))
  document.querySelectorAll('.answer-time').forEach((e) => (e.textContent = `${mins} min`))
  document.querySelectorAll('#max-declines, .max-declines').forEach((e) => (e.textContent = s.max_declines))
  $('#pen-range').textContent = `${s.penalty_min}–${s.penalty_max}%`
}).catch(() => {})

// Countdown labels ("3:12 left") on every [data-due] element, once a second.
setInterval(() => document.querySelectorAll('[data-due]').forEach((el) => {
  const s = Math.round((new Date(el.dataset.due) - Date.now()) / 1000)
  el.textContent = s > 0 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} left` : 'time up, moving on…'
}), 1000)

const head = (t) => `
  <div class="row" style="gap:8px"><span class="mono white" style="font-size:1.05rem">${esc(t.wo_number)}</span>${badge(t.priority)}${badge(t.status)}
    <span class="tiny dim" style="margin-left:auto">lineman ${t.attempt_no || 1} of ${settings.max_declines}</span></div>
  <div class="small"><span class="mono cyan">${esc(t.transformer_id)}</span> · ${esc(t.transformer?.village)} · <span class="amber">${esc(t.likely_fault)}</span></div>`

async function attemptsLine(t, el) {
  const full = await api.ticket(t.id)
  const items = full.attempts.filter((a) => a.outcome !== 'open')
  el.querySelector('.attempts').innerHTML = items.length
    ? 'Earlier: ' + items.map((a) => `${esc(a.lineman_name)} <span class="dim">(${esc(OUTCOME[a.outcome] || a.outcome)}${a.penalty_pct ? ` ${a.penalty_pct}%` : ''})</span>`).join(' · ')
    : ''
}

function decisionCard(t) {
  const el = document.createElement('div')
  el.className = 'card fade-in stack'
  el.style.gap = '12px'
  const who = esc(t.lineman?.name || 'Lineman')
  let body = ''
  if (t.status === 'reason_review') {
    body = `
      <div><div class="label-small">${who} declined. Reason given</div>
        <div class="msg-box">${esc(t.decline_reason || '(none)')}</div></div>
      <textarea class="input" rows="2" maxlength="500" placeholder="Note (sent to the lineman if you reject the reason)"></textarea>
      <label class="small" style="display:flex;flex-direction:column;gap:4px">
        <span class="label-small">Give the job to</span>
        <select class="input next"><option value="">Automatic: nearest free lineman</option></select>
      </label>
      <div class="row" style="gap:8px">
        <button class="btn btn-green" data-a="accept">✓ Accept reason · no penalty, give job to next lineman</button>
        <button class="btn btn-red" data-a="reject">✕ Reject reason · send penalty ticket</button>
      </div>`
  } else if (t.status === 'penalty_review') {
    body = `
      <div class="warn-box">${who} refused the penalty ticket. Set the pay deduction (${settings.penalty_min}–${settings.penalty_max}%). He gets a text on Telegram and the job goes to the next lineman.</div>
      <div class="row" style="gap:12px">
        <input type="range" min="${settings.penalty_min}" max="${settings.penalty_max}" step="0.5" value="${settings.penalty_min}" class="pct" style="flex:1" aria-label="Deduction percent">
        <span class="mono white pct-out" style="min-width:4ch;font-size:1.2rem">${settings.penalty_min}%</span>
      </div>
      <textarea class="input" rows="2" maxlength="500" placeholder="Note to the lineman (optional)"></textarea>
      <label class="small" style="display:flex;flex-direction:column;gap:4px">
        <span class="label-small">Give the job to</span>
        <select class="input next"><option value="">Automatic: nearest free lineman</option></select>
      </label>
      <div><button class="btn btn-red" data-a="penalty">Apply ${settings.penalty_min}% deduction</button></div>`
  } else {
    body = `
      <div class="warn-box">${esc(t.reviewer_note || 'Linemen declined')}. Assign a lineman personally; he cannot decline this job.</div>
      <div class="row" style="gap:8px">
        <select class="input who" style="flex:1"><option>Loading linemen…</option></select>
      </div>
      <textarea class="input" rows="2" maxlength="500" placeholder="Note (optional)"></textarea>
      <div><button class="btn btn-amber" data-a="assign">📌 Assign personally</button></div>`
  }
  el.innerHTML = head(t) + `<div class="tiny muted attempts"></div>` + body
  attemptsLine(t, el).catch(() => {})

  const pct = el.querySelector('.pct')
  if (pct) pct.oninput = () => {
    el.querySelector('.pct-out').textContent = `${pct.value}%`
    el.querySelector('[data-a="penalty"]').textContent = `Apply ${pct.value}% deduction`
  }
  const sel = el.querySelector('.who')
  if (sel) api.candidates(t.id).then((list) => {
    sel.innerHTML = list.map((c) => `<option value="${c.id}">${esc(c.name)} · ${c.distance_km} km${c.linked ? '' : ' · not on Telegram'}${c.previous_outcome ? ` · ${esc(OUTCOME[c.previous_outcome] || c.previous_outcome)}` : ''}</option>`).join('')
  }).catch((e) => toast(e.message, 'error'))
  // "Give the job to": automatic (nearest free lineman) or someone the supervisor picks
  const next = el.querySelector('.next')
  if (next) api.candidates(t.id).then((list) => {
    next.insertAdjacentHTML('beforeend', list.filter((c) => c.id !== t.lineman_id).map((c) =>
      `<option value="${c.id}">${esc(c.name)} · ${c.distance_km} km${c.linked ? '' : ' · not on Telegram'}${c.previous_outcome ? ` · earlier: ${esc(OUTCOME[c.previous_outcome] || c.previous_outcome)}` : ''}</option>`).join(''))
  }).catch(() => {})
  const nextId = () => (next && next.value ? Number(next.value) : null)

  el.querySelectorAll('[data-a]').forEach((btn) => (btn.onclick = async () => {
    const note = el.querySelector('textarea')?.value.trim() || ''
    const a = btn.dataset.a
    try {
      let r
      if (a === 'penalty') {
        if (!confirm(`Deduct ${pct.value}% from ${t.lineman?.name}'s pay for refusing ${t.wo_number}?\n\nHe will get a text message on Telegram.`)) return
        btn.disabled = true
        r = await api.penalty(t.id, Number(pct.value), note, nextId())
        toast(`${pct.value}% deduction applied${r.telegram_sent ? ' · lineman notified' : ''}. ${nextText(r.next)}`, 'warn')
      } else if (a === 'assign') {
        btn.disabled = true
        r = await api.assign(t.id, Number(sel.value), note)
        toast(`${t.wo_number} assigned to ${r.lineman}${r.telegram_sent ? ' · sent on Telegram' : ' · not reachable on Telegram'}`, 'ok')
      } else {
        btn.disabled = true
        r = await api.reasonReview(t.id, a, note, a === 'accept' ? nextId() : null)
        toast(a === 'accept' ? `Reason accepted. ${nextText(r.next)}` : `Reason rejected · penalty ticket sent${r.telegram_sent ? '' : ' (lineman not reachable)'}`, a === 'accept' ? 'ok' : 'warn')
      }
      refresh()
    } catch (e) {
      toast(e.message, 'error')
      btn.disabled = false
    }
  }))
  return el
}

const nextText = (n) => !n ? '' : n.status === 'supervisor_assign' ? `Now waiting for you to assign (${n.reason}).` : `Sent to ${n.lineman} (${n.distance_km} km).`

const cards = new Map() // `${id}:${status}` -> element, kept so typed notes survive polling
let waitSig = ''
let penSig = ''

async function refresh() {
  const [decide, waiting, pens] = await Promise.all([
    api.tickets('reason_review,penalty_review,supervisor_assign'), api.tickets('awaiting_response,assigned'), api.penalties()])

  const box = $('#decisions')
  const keys = new Set(decide.map((t) => `${t.id}:${t.status}`))
  for (const [k, el] of cards) if (!keys.has(k)) { el.remove(); cards.delete(k) }
  decide.forEach((t) => {
    const k = `${t.id}:${t.status}`
    if (!cards.has(k)) { const el = decisionCard(t); cards.set(k, el); box.append(el) }
  })
  $('#decisions-loading')?.remove()
  const empty = $('#decisions-empty')
  if (decide.length) empty?.remove()
  else if (!empty) box.insertAdjacentHTML('beforeend', '<div class="empty" id="decisions-empty">Nothing to decide. Declined reasons, penalties and jobs that need a personal assignment appear here.</div>')

  const sig = JSON.stringify(waiting.map((t) => [t.id, t.notice_level, t.response_due_at, t.lineman_id]))
  if (sig !== waitSig) {
    waitSig = sig
    $('#waiting').innerHTML = waiting.length ? waiting.map((t) => `
      <div class="row small wait-row" data-id="${t.id}">
        <span class="mono">${esc(t.wo_number)}</span><span class="mono cyan">${esc(t.transformer_id)}</span>
        <span class="muted">${esc(t.lineman?.name)} · lineman ${t.attempt_no || 1}/${settings.max_declines}</span>
        ${t.status === 'assigned' ? '<span class="badge b-slate" title="Telegram not delivered yet">Not delivered</span>'
          : `<span class="badge ${t.notice_level >= 2 ? 'b-red' : t.notice_level === 1 ? 'b-amber' : 'b-sky'}">${LEVEL[t.notice_level || 0]}</span>`}
        <span class="tiny dim" ${t.response_due_at ? `data-due="${esc(t.response_due_at)}"` : ''}></span>
        <span class="row" style="margin-left:auto;gap:6px">
          <button class="btn btn-ghost" data-r="accept">Record accept</button>
          <button class="btn btn-ghost" data-r="decline">${t.notice_level >= 2 ? 'Record reject' : 'Record decline…'}</button>
        </span>
      </div>`).join('') : '<div class="dim small">No lineman is being asked right now.</div>'
  }

  const psig = JSON.stringify(pens.map((p) => p.id))
  if (psig !== penSig) {
    penSig = psig
    $('#penalties').innerHTML = pens.length ? pens.map((p) => `
      <tr><td class="muted">${fmtTime(p.created_at)}</td><td>${esc(p.lineman_name)}</td>
        <td><span class="mono">${esc(p.wo_number)}</span> <span class="mono cyan">${esc(p.transformer_id)}</span></td>
        <td class="red mono">−${p.percent}%</td><td class="small">${esc(p.note || '')}</td>
        <td>${p.telegram_sent ? '<span class="badge b-green">sent</span>' : '<span class="badge b-slate">not sent</span>'}</td></tr>`).join('')
      : '<tr><td colspan="6" class="muted" style="text-align:center;padding:20px">No penalties so far.</td></tr>'
  }
}

$('#waiting').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-r]')
  if (!b) return
  const id = Number(b.closest('[data-id]').dataset.id)
  let reason = ''
  if (b.dataset.r === 'decline' && !b.textContent.includes('reject')) {
    reason = prompt('Reason the lineman gave for declining:')?.trim()
    if (!reason) return
  }
  b.disabled = true
  try {
    const r = await api.respond(id, b.dataset.r, reason)
    toast(`Recorded · ${r.status.replaceAll('_', ' ')}`, 'ok')
    waitSig = ''
    refresh()
  } catch (err) {
    toast(err.message, 'error')
    b.disabled = false
  }
})

poll(refresh)
