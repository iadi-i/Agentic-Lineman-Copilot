import { $, api, backupBadge, badge, decisionAnimation, esc, fmtTime, initShell, lightbox, photoUrl, poll, riskColor, simulatePhotoButton, toast } from './common.js'

initShell('review.html')

const cards = new Map() // ticket id -> card element (kept so a half-typed note isn't wiped by polling)
let waitingSig = ''

function reviewCard(t) {
  const el = document.createElement('div')
  el.className = 'card review-card fade-in'
  const src = photoUrl(t.photo_url)
  el.innerHTML = `
    <button class="photo-btn" type="button"><img src="${esc(src)}" alt="Repair photo for ${esc(t.wo_number)}"><span class="hint">🔍 Click to zoom</span></button>
    <div style="display:flex;flex-direction:column;gap:12px">
      <div class="row" style="gap:8px"><span class="mono white" style="font-size:1.1rem">${esc(t.wo_number)}</span>${badge(t.priority)}</div>
      <div><div class="mono cyan">${esc(t.transformer_id)} · <span style="font-family:inherit;color:var(--text)">${esc(t.transformer?.village)}</span></div>
        <div class="small muted">Lineman: ${esc(t.lineman?.name)} · photo at ${fmtTime(t.updated_at)}</div></div>
      <div><div class="label-small">Likely fault</div><div class="amber">${esc(t.likely_fault)}</div></div>
      <div><div class="label-small">Tools / spares required</div><div class="small" style="color:var(--text-2)">${t.tools_and_spares.map(esc).join(' · ')}</div></div>
      <textarea class="input" rows="2" maxlength="500" placeholder="Note to lineman (sent on Reject / Escalate)"></textarea>
      <div class="actions-3" style="margin-top:auto">
        <button class="btn btn-green" data-d="approve">✓ Approve</button>
        <button class="btn btn-red" data-d="reject">✕ Reject</button>
        <button class="btn btn-amber" data-d="escalate">⇪ Escalate</button>
      </div>
    </div>`
  el.querySelector('.photo-btn').onclick = () => lightbox(src)
  el.querySelectorAll('[data-d]').forEach((btn) => {
    btn.onclick = async () => {
      const decision = btn.dataset.d
      const buttons = el.querySelectorAll('[data-d]')
      buttons.forEach((b) => (b.disabled = true))
      try {
        const r = await api.review(t.id, decision, el.querySelector('textarea').value.trim())
        toast(`${t.wo_number}: ${{ approve: "approved", reject: "rejected", escalate: "escalated" }[decision]}${r.telegram_sent ? ' · lineman notified on Telegram' : ''}`, decision === 'approve' ? 'ok' : 'warn')
        cards.delete(t.id)
        await decisionAnimation(el, decision)
        refresh()
      } catch (e) {
        toast(e.message, 'error')
        buttons.forEach((b) => (b.disabled = false))
      }
    }
  })
  return el
}

// ------------------------------------------------------------ backup requests ("Need more linemen")
const backupCards = new Map() // `${id}:${status}:${dispatched}` -> card (kept so edits survive polling)

const waited = (iso) => {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso)) / 1000))
  return s < 3600 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
}
setInterval(() => document.querySelectorAll('[data-since]').forEach((el) => (el.textContent = `waiting ${waited(el.dataset.since)}`)), 1000)

function backupCard(r) {
  const el = document.createElement('div')
  el.className = 'card fade-in'
  const t = r.ticket || {}
  const risk = t.risk_now ?? t.risk_at_creation ?? 0
  const pending = r.status === 'pending'
  let tools = [...(pending ? r.tools_original : r.tools_final)]
  const photo = r.photo_url ? photoUrl(r.photo_url) : null
  el.innerHTML = `
    <div class="backup-card">
      <div class="stack" style="gap:10px">
        <div class="row" style="gap:8px"><span class="mono white" style="font-size:1.05rem">${esc(t.wo_number)}</span>${badge(t.priority)}${backupBadge(r.status)}</div>
        <div><span class="mono cyan">${esc(t.transformer_id)}</span> · ${esc(t.transformer?.village)}
          <div class="small"><span class="amber">${esc(t.likely_fault)}</span> · risk <b style="color:${riskColor(risk)}">${Math.round(risk)}%</b>${t.transformer_status ? ` · ${esc(t.transformer_status)}` : ''}</div></div>
        <div class="small">Requested by <b>${esc(r.lineman?.name || 'lineman')}</b>${r.lineman && !r.lineman.linked ? ' <span class="tiny amber">(not on Telegram)</span>' : ''}
          · <b class="white">${r.requested_count}</b> more · <span class="tiny dim" ${pending ? `data-since="${esc(r.created_at)}"` : ''}>${pending ? `waiting ${waited(r.created_at)}` : `decided ${fmtTime(r.decided_at)}`}</span></div>
        <div><div class="label-small">Reason</div><div class="msg-box small">${esc(r.reason || '(no reason given)')}</div>
          ${r.voice_url ? `<audio controls preload="none" src="${esc(photoUrl(r.voice_url))}" style="width:100%;margin-top:6px"></audio>` : ''}</div>
        ${photo ? `<img class="backup-photo" src="${esc(photo)}" alt="Site photo from ${esc(r.lineman?.name || 'the lineman')}">` : '<div class="tiny dim">No site photo sent.</div>'}
      </div>
      <div class="stack" style="gap:12px">${pending ? `
        <div class="row" style="gap:10px"><div class="label-small" style="margin:0">Linemen to send</div>
          <span class="stepper"><button class="btn btn-ghost" data-step="-1" aria-label="One fewer">−</button>
            <input class="input count" type="number" min="1" max="${r.max_count}" value="${r.requested_count}" aria-label="Number of linemen to send">
            <button class="btn btn-ghost" data-step="1" aria-label="One more">+</button></span>
          <span class="tiny dim">asked for ${r.requested_count}, max ${r.max_count}</span></div>
        <div class="tools-cols">
          <div><div class="label-small">Original tools & spares</div><ul class="tool-list orig"></ul></div>
          <div><div class="label-small">For the new crew</div><ul class="tool-list final"></ul>
            <form class="row add-tool" style="gap:6px;margin-top:6px"><input class="input" maxlength="80" placeholder="Add tool or spare" style="flex:1" aria-label="Add tool or spare"><button class="btn btn-ghost">Add</button></form></div>
        </div>
        <textarea class="input" rows="2" maxlength="500" placeholder="Note to the lineman (required to reject: tell him why, e.g. continue alone or retake the photo)"></textarea>
        <div class="row" style="gap:8px">
          <button class="btn btn-green" data-a="as-requested">✓ Approve as requested (${r.requested_count})</button>
          <button class="btn btn-amber" data-a="changed" disabled>✓ Approve with changes</button>
          <button class="btn btn-red" data-a="reject">✕ Reject</button>
        </div>` : `
        <div class="warn-box">Approved ${r.approved_count}; sent ${r.dispatched_count}${r.crew.length ? `: ${r.crew.filter((c) => c.role === 'backup').map((c) => esc(c.name)).join(', ')}` : ''}. <b>${r.approved_count - r.dispatched_count} still missing</b>: nobody else was free.</div>
        <div><div class="label-small">Tools & spares for the crew</div><div class="small">${r.tools_final.map(esc).join(' · ') || '–'}</div></div>
        <div><div class="label-small">Assign a lineman yourself (anyone, even if busy)</div>
          <div class="row" style="gap:8px;margin-top:4px">
            <select class="input pick" style="flex:1"><option value="">Loading linemen…</option></select>
            <button class="btn btn-green" data-a="assign">📌 Assign as backup</button></div></div>
        <div class="row" style="gap:8px">
          <button class="btn btn-amber" data-a="retry">↻ Look again for free linemen</button>
          <button class="btn btn-ghost" data-a="close">Close request (keep ${r.dispatched_count})</button>
        </div>`}
      </div>
    </div>`
  if (photo) el.querySelector('.backup-photo').onclick = () => lightbox(photo)
  const pick = el.querySelector('.pick')
  if (pick) api.backupCandidates(r.id).then((list) => {
    pick.innerHTML = list.length ? list.map((c) => `<option value="${c.id}">${esc(c.name)} · ${c.distance_km} km · ${c.busy ? '⚠ on another job' : 'free'}${c.linked ? '' : ' · not on Telegram'}</option>`).join('')
      : '<option value="">No other approved lineman</option>'
  }).catch((e) => toast(e.message, 'error'))

  const count = el.querySelector('.count')
  const changedBtn = el.querySelector('[data-a="changed"]')
  const same = () => Number(count.value) === r.requested_count && JSON.stringify(tools) === JSON.stringify(r.tools_original)
  const renderTools = () => {
    if (!pending) return
    el.querySelector('.orig').innerHTML = r.tools_original.map((x) => `<li class="${tools.includes(x) ? '' : 'removed'}">${esc(x)}</li>`).join('') || '<li class="dim">none</li>'
    el.querySelector('.final').innerHTML = tools.map((x, i) => `<li class="${r.tools_original.includes(x) ? '' : 'added'}">${esc(x)}<button type="button" data-rm="${i}" aria-label="Remove ${esc(x)}">✕</button></li>`).join('') || '<li class="dim">none</li>'
    changedBtn.disabled = same()
    changedBtn.textContent = `✓ Approve with changes (${count.value})`
  }
  if (pending) {
    renderTools()
    el.querySelectorAll('[data-step]').forEach((b) => (b.onclick = () => {
      count.value = Math.min(r.max_count, Math.max(1, Number(count.value) + Number(b.dataset.step)))
      renderTools()
    }))
    count.oninput = renderTools
    el.querySelector('.final').onclick = (e) => {
      const b = e.target.closest('[data-rm]')
      if (b) { tools.splice(Number(b.dataset.rm), 1); renderTools() }
    }
    el.querySelector('.add-tool').onsubmit = (e) => {
      e.preventDefault()
      const input = e.target.querySelector('input')
      const v = input.value.trim().replace(/\s+/g, ' ')
      if (v && !tools.some((x) => x.toLowerCase() === v.toLowerCase())) tools.push(v)
      input.value = ''
      renderTools()
    }
  }

  el.querySelectorAll('[data-a]').forEach((btn) => (btn.onclick = async () => {
    const a = btn.dataset.a
    const note = el.querySelector('textarea')?.value.trim() || ''
    const buttons = el.querySelectorAll('[data-a]')
    try {
      let res
      if (a === 'reject') {
        if (!note) { toast('Write a note so the lineman knows why (e.g. continue alone, or retake the photo).', 'warn'); el.querySelector('textarea').focus(); return }
        buttons.forEach((b) => (b.disabled = true))
        res = await api.backupDecision(r.id, { decision: 'reject', note })
        toast(`${t.wo_number}: backup rejected${res.telegram_sent ? ' · lineman told on Telegram' : ' · lineman not reachable on Telegram'}`, 'warn')
      } else if (a === 'as-requested' || a === 'changed') {
        const n = Number(count.value)
        if (a === 'changed' && !(n >= 1 && n <= r.max_count)) { toast(`Choose between 1 and ${r.max_count} linemen`, 'error'); return }
        buttons.forEach((b) => (b.disabled = true))
        res = await api.backupDecision(r.id, a === 'as-requested'
          ? { decision: 'approve', approved_count: r.requested_count, tools_final: r.tools_original, note }
          : { decision: 'approve', approved_count: n, tools_final: tools, note })
        toast(dispatchText(t, res.dispatch), res.dispatch.short ? 'warn' : 'ok')
      } else if (a === 'assign') {
        if (!pick.value) return
        const label = pick.selectedOptions[0].textContent
        if (label.includes('on another job') && !confirm(`${label.split(' · ')[0]} is on another job. Send him to ${t.wo_number} as backup anyway?`)) return
        btn.disabled = true
        res = await api.backupAssign(r.id, Number(pick.value))
        toast(`${t.wo_number}: ${res.lineman} assigned as backup${res.telegram_sent ? ' · sent on Telegram' : ' · not reachable on Telegram'}${res.short ? ` · ${res.short} still missing` : ''}`, 'ok')
      } else if (a === 'retry') {
        btn.disabled = true
        res = await api.backupDispatch(r.id)
        toast(dispatchText(t, res), res.short ? 'warn' : 'ok')
      } else {
        btn.disabled = true
        await api.backupClose(r.id)
        toast(`${t.wo_number}: request closed`, 'ok')
      }
      refreshBackups()
    } catch (e) {
      toast(e.message, 'error')
      buttons.forEach((b) => (b.disabled = false))
      if (changedBtn) changedBtn.disabled = same()
    }
  }))
  return el
}

const dispatchText = (t, d) => !d ? '' : d.dispatched_now.length
  ? `${t.wo_number}: sent ${d.dispatched_now.join(', ')}${d.not_reachable.length ? ` (not reachable on Telegram: ${d.not_reachable.join(', ')})` : ''}.${d.short ? ` ${d.short} short: nobody else is free.` : ''}`
  : `${t.wo_number}: no lineman is free right now. ${d.short} still needed; try again later.`

async function refreshBackups() {
  const list = await api.backupRequests()
  const box = $('#backups')
  const keys = new Set(list.map((r) => `${r.id}:${r.status}:${r.dispatched_count}`))
  for (const [k, el] of backupCards) if (!keys.has(k)) { el.remove(); backupCards.delete(k) }
  list.forEach((r) => {
    const k = `${r.id}:${r.status}:${r.dispatched_count}`
    if (!backupCards.has(k)) { const el = backupCard(r); backupCards.set(k, el); box.append(el) }
  })
  $('#backups-loading')?.remove()
  const empty = $('#backups-empty')
  if (list.length) empty?.remove()
  else if (!empty) box.insertAdjacentHTML('beforeend', '<div class="empty" id="backups-empty">No backup requests. When a lineman taps “👷 Need more linemen” in Telegram it appears here.</div>')
}

async function refresh() {
  refreshBackups().catch((e) => console.warn(e))
  const [pending, waiting] = await Promise.all([api.tickets('pending_review'), api.tickets('assigned,awaiting_photo,retake')])

  // Pending review: add new cards, remove finished ones, keep the rest untouched.
  const box = $('#pending')
  const ids = new Set(pending.map((t) => t.id))
  for (const [id, el] of cards) if (!ids.has(id)) { el.remove(); cards.delete(id) }
  pending.forEach((t) => {
    if (!cards.has(t.id)) {
      const el = reviewCard(t)
      cards.set(t.id, el)
      box.append(el)
    }
  })
  $('#pending-loading')?.remove()
  const empty = $('#pending-empty')
  if (pending.length) empty?.remove()
  else if (!empty) box.insertAdjacentHTML('beforeend', '<div class="empty" id="pending-empty">No photos waiting for review. When a lineman sends a photo to the bot it appears here within a few seconds.</div>')

  // Waiting for photo: re-render only when something changed (keeps file pickers stable).
  const sig = JSON.stringify(waiting.map((t) => [t.id, t.status, t.reviewer_note]))
  if (sig !== waitingSig) {
    waitingSig = sig
    $('#waiting-card').classList.toggle('hidden', !waiting.length)
    const list = $('#waiting')
    list.innerHTML = ''
    waiting.forEach((t) => {
      const row = document.createElement('div')
      row.className = 'row small'
      row.classList.add('wait-row')
      row.innerHTML = `<span class="mono">${esc(t.wo_number)}</span><span class="mono cyan">${esc(t.transformer_id)}</span>
        <span class="muted">${esc(t.transformer?.village)} · ${esc(t.lineman?.name)}</span>${badge(t.status)}
        ${t.reviewer_note ? `<span class="tiny orange">"${esc(t.reviewer_note)}"</span>` : ''}<span style="margin-left:auto"></span>`
      row.lastElementChild.append(simulatePhotoButton(t.id, refresh))
      list.append(row)
    })
  }
}

poll(refresh)
