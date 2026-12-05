import { $, api, esc, fmtTime, initShell, onStats, poll, toast } from './common.js'

initShell('linemen.html')

onStats((s) => {
  const name = s.telegram?.bot_username
  $('#bot-name').innerHTML = name ? `<a href="https://t.me/${esc(name)}" target="_blank" rel="noopener">@${esc(name)}</a>` : 'the bot'
  $('#no-bot').classList.toggle('hidden', !!name)
})

let lastSig = ''
let linemen = []
let villages = []
const LANGS = { odia: 'Odia (ଓଡ଼ିଆ)', hindi: 'Hindi (हिन्दी)', english: 'English' }

const villageOptions = (selected = '') => `<option value="">Choose base village…</option>` +
  villages.map((v) => `<option value="${esc(v.name)}" ${v.name === selected ? 'selected' : ''}>${esc(v.name)} (${v.transformers} transformer${v.transformers > 1 ? 's' : ''})</option>`).join('')

const villagesReady = api.villages().then((v) => {
  villages = v
  $('#add-form .village-select').innerHTML = villageOptions()
}).catch(() => {})

// ------------------------------------------------------------ Add lineman (supervisor)
$('#add-btn').onclick = () => { $('#add-form').classList.toggle('hidden'); $('#add-form [name=name]').focus() }
$('#add-cancel').onclick = () => $('#add-form').classList.add('hidden')
$('#add-form').onsubmit = async (e) => {
  e.preventDefault()
  const f = e.target
  const body = Object.fromEntries(new FormData(f))
  if (!body.base_village) { toast('Choose his base village', 'warn'); return }
  const btn = f.querySelector('[type=submit]')
  btn.disabled = true
  try {
    const r = await api.addLineman(body)
    toast(`${r.name} added (ID ${r.id}). He links Telegram by sending ${r.start_command} to the bot.`, 'ok')
    f.reset()
    f.classList.add('hidden')
    refresh(true)
  } catch (err) { toast(err.message, 'error') } finally { btn.disabled = false }
}

// ------------------------------------------------------------ Registration requests (from Telegram)
const regCards = new Map()

function regCard(p) {
  const el = document.createElement('div')
  el.className = 'card fade-in stack'
  el.style.gap = '12px'
  const known = villages.some((v) => v.name === p.base_village)
  el.innerHTML = `
    <div class="row" style="gap:8px"><span class="badge b-violet">🆕 Registering</span>
      <span class="white" style="font-weight:500">${esc(p.name)}</span><span class="tiny dim">via ${esc(p.registered_via || 'telegram')} · ${fmtTime(p.registered_at)}</span></div>
    ${p.same_phone_as ? `<div class="warn-box">⚠ Same phone number as ${esc(p.same_phone_as)}. Check before approving.</div>` : ''}
    <div class="grid grid-2" style="gap:12px">
      <label class="stack" style="gap:4px"><span class="label-small">Full name</span><input class="input" data-f="name" maxlength="60" value="${esc(p.name)}"></label>
      <label class="stack" style="gap:4px"><span class="label-small">Mobile number</span><input class="input" data-f="phone" maxlength="20" value="${esc(p.phone || '')}"></label>
      <label class="stack" style="gap:4px"><span class="label-small">Language</span><select class="input" data-f="language">${Object.entries(LANGS).map(([k, v]) => `<option value="${k}" ${k === p.language ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
      <label class="stack" style="gap:4px"><span class="label-small">Base village</span>
        <select class="input village-select" data-f="base_village">${p.location_known && !known ? `<option value="">Keep his shared location: ${esc(p.base_village)}</option>` + villages.map((v) => `<option value="${esc(v.name)}">${esc(v.name)}</option>`).join('') : villageOptions(known ? p.base_village : '')}</select>
        <span class="tiny dim">He said: “${esc(p.base_village)}”${p.location_known ? ' (location shared)' : ' (typed; choose the nearest village)'}</span></label>
    </div>
    <textarea class="input" rows="2" maxlength="300" placeholder="Note to him (sent if you reject)"></textarea>
    <div class="row" style="gap:8px">
      <button class="btn btn-green" data-a="approve">✓ Approve · add to field team</button>
      <button class="btn btn-red" data-a="reject">✕ Reject</button>
    </div>`
  el.querySelectorAll('[data-a]').forEach((b) => (b.onclick = async () => {
    const val = (f) => el.querySelector(`[data-f="${f}"]`).value.trim()
    const buttons = el.querySelectorAll('[data-a]')
    try {
      if (b.dataset.a === 'approve') {
        if (!val('base_village') && !p.location_known) { toast('Choose his base village first', 'warn'); return }
        buttons.forEach((x) => (x.disabled = true))
        const r = await api.approveLineman(p.id, { name: val('name'), phone: val('phone') || null, language: val('language'), base_village: val('base_village') || null })
        toast(`${r.name} approved (ID ${r.id})${r.telegram_sent ? ' · told on Telegram' : ''}. He now gets work orders.`, 'ok')
      } else {
        if (!confirm(`Reject the registration of ${p.name}? He will be told on Telegram and get no work orders.`)) return
        buttons.forEach((x) => (x.disabled = true))
        const r = await api.rejectLineman(p.id, el.querySelector('textarea').value.trim())
        toast(`${r.name}'s registration rejected${r.telegram_sent ? ' · told on Telegram' : ''}`, 'warn')
      }
      refreshRegs()
      refresh(true)
    } catch (err) {
      toast(err.message, 'error')
      buttons.forEach((x) => (x.disabled = false))
    }
  }))
  return el
}

async function refreshRegs() {
  await villagesReady
  const list = await api.registrations()
  const ids = new Set(list.map((p) => p.id))
  for (const [id, el] of regCards) if (!ids.has(id)) { el.remove(); regCards.delete(id) }
  list.forEach((p) => { if (!regCards.has(p.id)) { const el = regCard(p); regCards.set(p.id, el); $('#registrations').append(el) } })
  $('#reg-section').classList.toggle('hidden', !list.length)
}
poll(refreshRegs)

function card(l) {
  const others = linemen.filter((o) => o.id !== l.id)
  // Someone who is not linked but still holds open work orders (e.g. he left the job): offer to move them.
  const reassign = !l.linked && l.open_tickets > 0 && others.length ? `
      <div class="warn-box row" style="margin-top:10px;gap:8px">
        <span>⚠ ${l.open_tickets} open work order(s) still with ${esc(l.name.split(' ')[0])}.</span>
        <span style="margin-left:auto" class="row">
          <select class="input" data-to="${l.id}" style="width:auto;padding:6px 10px">
            ${others.map((o) => `<option value="${o.id}">${esc(o.name)}${o.linked ? '' : ' (not linked)'}</option>`).join('')}
          </select>
          <button class="btn btn-amber" data-reassign="${l.id}">Reassign</button>
        </span>
      </div>` : ''
  return `
    <div class="card">
      <div class="row" style="gap:16px">
        <div class="avatar" style="width:48px;height:48px;font-size:1rem">${esc(l.name.split(' ').map((p) => p[0]).join(''))}</div>
        <div style="flex:1">
          <div class="white" style="font-weight:500">${esc(l.name)} <span class="mono tiny dim">ID ${l.id}</span></div>
          <div class="small muted">Base: ${esc(l.base_village)} · Language: ${LANGS[l.language] || esc(l.language)}${l.lang_chosen ? ' <span class="tiny dim">(chosen in Telegram)</span>' : ''} · ${l.open_tickets} open ticket(s)${l.backup_jobs?.length ? ` · <span class="amber">backup on ${l.backup_jobs.map(esc).join(', ')}</span>` : ''}</div>
          ${l.penalty_count ? `<div class="small red" style="margin-top:2px">⚠ ${l.penalty_count} penalt${l.penalty_count === 1 ? 'y' : 'ies'} · total −${l.penalty_total_pct}% pay deducted</div>` : ''}
        </div>
        <div style="text-align:right">${l.linked
          ? `<span class="badge b-green" style="padding:4px 12px">✓ Linked to Telegram</span>
             <div class="tiny dim" style="margin-top:4px">since ${fmtTime(l.linked_at)}</div>
             <button class="btn btn-ghost" data-unlink="${l.id}" style="margin-top:8px;padding:5px 12px;font-size:.8rem">Unlink</button>`
          : `<span class="badge b-amber" style="padding:4px 12px">Not linked</span><div class="mono tiny dim" style="margin-top:4px">send: /start ${l.id}</div>`}</div>
      </div>${reassign}
    </div>`
}

async function refresh(force = false) {
  linemen = await api.linemen()
  const sig = JSON.stringify(linemen.map((l) => [l.id, l.linked, l.linked_at, l.open_tickets, l.penalty_count]))
  if (!force && sig === lastSig) return   // keep an open dropdown intact between polls
  lastSig = sig
  $('#linemen').innerHTML = linemen.map(card).join('')
}

$('#linemen').addEventListener('click', async (e) => {
  const un = e.target.closest('[data-unlink]')
  const re = e.target.closest('[data-reassign]')
  if (!un && !re) return
  const btn = un || re
  try {
    if (un) {
      const l = linemen.find((x) => x.id === Number(un.dataset.unlink))
      if (!confirm(`Unlink ${l.name} from Telegram?\n\nHe will get a message, stop receiving work orders, and new faults will go to linked linemen. He can rejoin any time with /start.`)) return
      btn.disabled = true
      const r = await api.unlinkLineman(l.id)
      toast(`${r.name} unlinked${r.open_tickets ? ` · ${r.open_tickets} open work order(s) need a new lineman` : ''}`, r.open_tickets ? 'warn' : 'ok')
    } else {
      const from = Number(re.dataset.reassign)
      const to = Number($(`[data-to="${from}"]`).value)
      btn.disabled = true
      const r = await api.reassignLineman(from, to)
      toast(`${r.moved} work order(s) moved to ${linemen.find((x) => x.id === to)?.name}`, 'ok')
    }
    refresh(true)
  } catch (err) {
    toast(err.message, 'error')
    btn.disabled = false
  }
})

poll(refresh)
