(function () {
'use strict';
const root = document.getElementById('xb'), main = document.getElementById('xb-main');
let S = JSON.parse(document.getElementById('xb-state').textContent);

const KINDS = ['DREAD','CARRIER','FAX','OTHER'];
// надписи: исходный текст английский, перевод из каталога Django (xixbuild/locale)
const fmt = (text, values) => interpolate(text, values, true);
const TITLE = {DREAD:gettext('DREADNOUGHTS'), CARRIER:gettext('CARRIERS'), FAX:gettext('FORCE AUXILIARIES'), OTHER:gettext('OTHER')};
const ENGLISH = {DREAD:'DREADNOUGHTS', CARRIER:'CARRIERS', FAX:'FORCE AUXILIARIES', OTHER:'OTHER'};
const STATUS = [gettext('New'), gettext('Building'), gettext('Contract issued'), gettext('Accepted')];
const BADGE = ['danger','warning','primary','success'];
const NEXT = ['', gettext('I issued the contract'), gettext('Pilot accepted')];
const SOURCE = {built:gettext('built'), hauled:gettext('delivered')};
const FIT_STATUS = ['', gettext('In progress'), gettext('Contract to builder'), gettext('Accepted')];
const FIT_NEXT = ['', gettext('I issued the contract'), gettext('Builder accepted')];

const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => Math.round(n).toLocaleString('ru-RU');
const isk = n => money(n) + ' ISK';
const short = n => (n/1e9).toLocaleString('en-US',{maximumFractionDigits:2}) + 'b';
const m3 = n => n.toLocaleString('ru-RU',{maximumFractionDigits:0}) + ' m³';
const render = (id,size=128) => `https://images.evetech.net/types/${id}/render?size=${size}`;
const icon = id => `https://images.evetech.net/types/${id}/icon?size=64`;
const pic = (id,mod) => mod ? icon(id) : render(id);

let step = 1, kind = 'DREAD', draft = null, sent = [], due = '', busy = false, againNote = '';
let modFmt = 'all', modQ = '', modSel = new Map();
let pickedNo = null, tabQ = 'all', query = '';
let section = 'hulls', saved = false;
let recSel = new Set(), recQ = '', recSt = 'all', recMsg = '';
const quotes = {}, typed = {};   // по форме (буква вида + номер части): ориентиры с сервера и набранное


// корзина живёт в браузере до подтверждения; цены и состав сервер всё равно считает сам
const CART = 'xixbuild-cart-' + S.me.id;
// корзина начинается пустой; неотправленная с прошлого раза лишь предлагается, сама ни к чему не добавляется
let cart = [], left = null;
try { const was = JSON.parse(localStorage.getItem(CART)); if (was && was.items && was.items.length) left = was; } catch (e) { left = null; }
const keep = () => { if (cart.length) { localStorage.setItem(CART, JSON.stringify({at: Date.now(), items: cart})); left = null; } else if (!left) localStorage.removeItem(CART); };
const inCart = id => cart.findIndex(p => !p.mod && p.id === id);

const hull = id => S.hulls.find(h => h.id === id);
const module_ = id => S.modules.find(m => m.id === id);
const fitOf = p => hull(p.id).fits.find(f => f.id === p.fit) || null;
const offer = f => f ? f.rows.filter(r => r.offer) : [];
const picked = p => offer(fitOf(p)).filter(r => p.sel[r.k]).map(r => ({...r, q:p.sel[r.k]}));
const total = list => list.reduce((a,p) => a + (p.mod ? 0 : hull(p.id).price * p.count), 0);
// то, чего в витрине больше нет, из корзины убираем
function tidy() {
  cart = cart.filter(p => p.mod ? module_(p.id) : hull(p.id));
  for (const p of cart.concat(draft || [])) {
    if (p.mod || !hull(p.id)) continue;
    const offered = new Map(offer(fitOf(p)).map(r => [r.k, r.q]));
    for (const k of Object.keys(p.sel)) { if (!offered.has(k)) delete p.sel[k]; else p.sel[k] = Math.min(p.sel[k], offered.get(k)); }
  }
  keep();
  if (draft && !hull(draft.id)) { draft = null; if (step === 2) step = 1; }
}

// единый счётчик на весь модуль: − и + внутри поля
const stepBox = (input, dec, inc) => `<span class="step"><button type="button" ${dec} aria-label="${gettext('Less')}">−</button><input type="text" inputmode="numeric" ${input}><button type="button" ${inc} aria-label="${gettext('More')}">+</button></span>`;
const pill = on => `btn btn-sm rounded-pill px-3 ${on?'btn-primary':'btn-secondary'}`;
const line = (a,b,cls='border-bottom') => `<div class="d-flex justify-content-between gap-3 py-2 ${cls}"><span>${a}</span><span>${b}</span></div>`;
const card = body => `<div class="card"><div class="card-body">${body}</div></div>`;
const stateBadge = s => `<span class="badge state ${s.c}">${s.t}</span>`;
const stage = st => ({t:STATUS[st], c:'text-bg-'+BADGE[st]});

// ---- связь с сервером ----
function showError(text) {
  const box = document.getElementById('xb-error');
  box.textContent = text || ''; box.hidden = !text;
  if (text) box.scrollIntoView({block:'nearest'});
}
async function call(path, body) {
  if (busy) return null;
  busy = true; if (body) showError('');
  try {
    const options = body ? {method:'POST', body:JSON.stringify(body), headers:{'Content-Type':'application/json',
      'X-CSRFToken':root.querySelector('[name=csrfmiddlewaretoken]').value}} : {};
    const response = await fetch(root.dataset.api + path, {credentials:'same-origin', ...options});
    const data = await response.json();
    if (data.state) { S = data.state; tidy(); }
    if (!response.ok) { draw(); showError(data.error || gettext('Something went wrong')); return null; }
    return data;
  } catch (e) {
    showError(gettext('The server did not respond. Reload the page.')); return null;
  } finally { busy = false; }
}

// ---- магазин ----
const kindBar = () => {
  const open = KINDS.filter(k => families(k).length);
  const sample = S.modules.find(r => r.n === 'Siege Module II') || S.modules[0];
  if (!open.length) return '';
  const cur = (kind === 'MODULES' && sample) || open.includes(kind) ? kind : open[0];
  const type = (key,src,name,eng) => `<button class="btn d-flex align-items-center gap-2 text-start ${key===cur?'btn-primary':'btn-secondary'}" data-do="kind" data-a="${key}"><img class="rounded" src="${src}" alt=""><span class="d-flex flex-column lh-sm"><b class="fs-5">${name}</b>${eng&&eng!==name?`<span class="small opacity-75">${eng}</span>`:''}</span></button>`;
  return `<div class="types mb-3">${open.map(k=>type(k,render(families(k)[0][0].id),TITLE[k],ENGLISH[k])).join('')}${sample?type('MODULES',icon(sample.id),gettext('MODULES'),'MODULES'):''}</div>`;
};
const steps = () => `<div class="d-flex flex-wrap align-items-center justify-content-center gap-2 mb-3">${[gettext('1. Ship'), gettext('2. Modules'), gettext('3. Order')].map((t,i)=>`<button class="badge rounded-pill fs-6 fw-normal px-3 py-2 ${step===i+1?'text-bg-primary':'border text-body bg-transparent'}" data-do="go" data-a="${i+1}" ${i===1&&!draft?'disabled':''}>${t}</button>`).join('')}
  ${cart.length&&step!==3?`<button class="btn btn-sm btn-success rounded-pill px-3" data-do="go" data-a="3">${gettext('In the order:')} ${cart.length}${total(cart)?' · '+isk(total(cart)):''}</button>`:''}</div>`;
const baseName = s => s.replace(/ (Navy|Fleet) Issue$/,'');
// родственные корпуса (обычный и Navy/Fleet) стоят одним столбцом
function families(k) {
  const list = S.hulls.filter(h => h.kind === k);
  return [...new Set(list.map(h => baseName(h.ship)))].map(b => list.filter(h => baseName(h.ship) === b));
}
const good = h => `<button class="card good p-0 overflow-hidden text-start" data-do="ship" data-a="${h.id}">
  <span class="pic"><img src="${render(h.id,512)}" alt="${esc(h.ship)}"></span>
  <span class="card-body d-flex flex-column gap-1 p-2 w-100"><span class="fs-5 fw-bold">${esc(h.ship)}</span>
  <span class="d-flex flex-wrap justify-content-between align-items-center gap-2"><span class="fw-bold text-nowrap">${isk(h.price)}</span><span class="btn btn-sm btn-primary text-uppercase">${gettext('Select')}</span></span>${h.note?`<span class="small text-body-secondary">${esc(h.note)}</span>`:''}</span></button>`;

const modShown = r => (modFmt==='all' || r.fmts.includes(modFmt)) && r.n.toLowerCase().includes(modQ.toLowerCase());
const grpShown = g => S.modules.some(r => r.grp === g && modShown(r));
const modQty = () => [...modSel.values()].reduce((a,n) => a+n, 0);
const modTotal = () => `<span>${fmt(gettext('Selected: <b>%(n)s items</b>, %(q)s pcs'), {n:modSel.size, q:modQty()})}</span><button class="btn btn-sm btn-success" data-do="addMods" ${modSel.size?'':'disabled'}>${gettext('Add to order')}</button>`;
function modList() {
  const fmts = ['all', ...KINDS.filter(k => S.modules.some(r => r.fmts.includes(k)))];
  return `<div class="card mcard mx-auto"><div class="card-body">
    <div class="d-flex flex-wrap gap-2 mb-2">${fmts.map(k=>`<button class="${pill(modFmt===k)}" data-do="fmt" data-a="${k}">${k==='all'?gettext('All'):TITLE[k]}</button>`).join('')}</div>
    <input type="search" class="form-control mb-3" placeholder="${gettext('Module name')}" aria-label="${gettext('Module search')}" value="${esc(modQ)}" data-in="findMod">
    <div class="list pick mods"><div class="li head"><span></span><span>${gettext('Module')}</span><span>${gettext('Volume')}</span><span class="text-center">${gettext('Pcs')}</span><span></span></div>
    ${S.modules.map((r,i)=>{const n=modSel.get(r.id)||0, head = i && S.modules[i-1].grp===r.grp ? '' : `<div class="li grp" data-g="${esc(r.grp)}" ${grpShown(r.grp)?'':'hidden'}>${esc(r.grp)}</div>`;
      return head + `<div class="li ${n?'on':''}" data-mod="${r.id}" ${modShown(r)?'':'hidden'}><img class="rounded" loading="lazy" src="${icon(r.id)}" alt=""><label>${esc(r.n)}</label><span>${m3(r.vol)}</span>
      <span class="qty">${stepBox(`value="${n}" aria-label="${gettext('Pcs')}" data-in="typeMod" data-a="${r.id}"`, `data-do="mod" data-a="${r.id}" data-b="-1" ${n?'':'disabled'}`, `data-do="mod" data-a="${r.id}" data-b="1"`)}</span><span>${r.made?'':`<span class="badge text-bg-warning">${gettext('delivery')}</span>`}</span></div>`;}).join('')}</div></div>
  <div class="card-footer position-sticky bottom-0 bg-body d-flex flex-wrap justify-content-between align-items-center gap-3 py-3" id="xb-mtotal">${modTotal()}</div></div>`;
}
function page1() {
  const open = KINDS.filter(k => families(k).length);
  if (!open.length) return card(gettext('No hulls for sale yet.'));
  const sample = S.modules.find(r => r.n === 'Siege Module II') || S.modules[0];
  if (!(kind === 'MODULES' && sample) && !open.includes(kind)) kind = open[0];
  return `${kind==='MODULES' ? modList() : `<div class="families" style="grid-template-columns:repeat(${Math.max(families(kind).length,4)},240px)">${families(kind).map(f=>`<div class="family">${f.map(good).join('')}</div>`).join('')}</div>`}`;
}
// сколько всего штук и какой объём выходит на все заказанные корабли
const rowTotal = (r,n) => money(n*draft.count);
const rowVol = (r,n) => m3(r.vol*(n||r.q)*draft.count);
function pickRow(r) {
  if (!r.offer) return `<div class="li off ${draft.count>1?'multi':''}"><span></span><label class="${r.made?'':'nomade'}">${esc(r.n)} <span class="small">${gettext('on the market')}</span></label><span class="text-center small">×${r.q}</span>${draft.count>1?'<span></span>':''}<span></span></div>`;
  const i = offer(fitOf(draft)).indexOf(r), n = draft.sel[r.k] || 0;
  return `<div class="li ${n?'on':''} ${n&&n<r.q?'part':''} ${draft.count>1?'multi':''}" data-i="${i}"><input class="form-check-input" type="checkbox" id="xb-m${i}" ${n?'checked':''} data-do="toggle" data-a="${i}"><label for="xb-m${i}" class="${r.made?'':'nomade'}">${esc(r.n)}</label>
  <span class="qty">${stepBox(`value="${n}" aria-label="${gettext('Pcs')}" data-in="typeQty" data-a="${i}"`, `data-role="dec" data-do="qty" data-a="${i}" data-b="-1" ${n?'':'disabled'}`, `data-role="inc" data-do="qty" data-a="${i}" data-b="1" ${n<r.q?'':'disabled'}`)}<span class="of">${fmt(gettext('of %(n)s'), {n:r.q})}</span></span>
  ${draft.count>1?`<span class="fw-bold" data-role="total">${rowTotal(r,n)}</span>`:''}<span data-role="vol">${rowVol(r,n)}</span></div>`;
}
const totals = p => line(gettext('Hull'),isk(hull(p.id).price)) + line(fmt(gettext('Modules: %(n)s items'), {n:picked(p).length}), picked(p).length?gettext("at the supplier's price"):'—');
const grand = p => line(p.count>1?gettext('Total for hulls'):gettext('Total for hull'), isk(hull(p.id).price*p.count), 'fs-5 fw-bold');
function page2() {
  const p = draft, h = hull(p.id), f = fitOf(p), shown = f ? f.rows.filter(r => r.shown) : [];
  const mods = !h.fits.length ? `<p class="text-body-secondary">${gettext('No doctrine fits for this hull: only the hull is ordered.')}</p>` : `
    <div class="d-flex flex-wrap gap-2 mb-2">${h.fits.map(f=>`<button class="${pill(f.id===p.fit)}" data-do="fit" data-a="${f.id}">${esc(f.name)}</button>`).join('')}</div>
    ${shown.some(r=>!r.offer)?`<div class="small text-body-secondary">${fmt(gettext('Greyed-out items can be bought on the %(m)s market'), {m:esc(S.market||gettext('alliance'))})}</div>`:''}
    <div class="d-flex align-items-start gap-3 mt-2"><div class="list pick"><div class="li head ${p.count>1?'multi':''}"><span></span><span>${gettext('Module')}</span><span class="text-center">${p.count>1?gettext('Per ship'):gettext('Pcs')}</span>${p.count>1?`<span data-role="head">${fmt(gettext('Total for %(n)s'), {n:p.count})}</span>`:''}<span>${gettext('Volume')}</span></div>${shown.map(pickRow).join('')}</div>
    <div class="d-flex gap-2 ms-auto"><button class="btn btn-sm btn-secondary" data-do="pickAll">${gettext('Select all')}</button><button class="btn btn-sm btn-secondary" data-do="pickNone">${gettext('Clear all')}</button></div></div>`;
  return `<div class="card shipcard"><div class="card-body">
  <div class="d-flex flex-wrap align-items-start justify-content-between gap-4 mb-3">
    <div class="hero d-flex align-items-center gap-3"><img class="rounded" src="${render(h.id,512)}" alt=""><div><h4>${esc(h.ship)}</h4><span class="small text-body-secondary">${gettext('hull')} ${short(h.price)} ${esc(h.note)}</span></div></div>
    <div class="side border-start ps-3"><h5>${gettext('Ship total')}</h5>
      <div id="xb-totals">${totals(p)}</div>
      <div class="d-flex justify-content-between align-items-center py-2 border-bottom"><span>${gettext('Ships')}</span>${stepBox(`value="${p.count}" aria-label="${gettext('Ships')}" data-in="typeCount"`, `data-do="count" data-a="-1" ${p.count>1?'':'disabled'}`, 'data-do="count" data-a="1"')}</div>
      <div id="xb-grand">${grand(p)}</div>
      <div class="d-flex justify-content-end gap-2 mt-2"><button class="btn btn-sm btn-secondary" data-do="go" data-a="1">${gettext('Back to ships')}</button><button class="btn btn-sm btn-success" data-do="add">${inCart(p.id) >= 0 ? gettext('Save in the order') : gettext('Place order')}</button></div></div>
  </div>
  ${mods}</div></div>`;
}
function page3() {
  if (sent.length) return card(`<h5>${fmt(gettext('Order %(no)s sent'), {no:esc(sent[0].split('/')[0])})}${sent.length>1?fmt(gettext(' (lines: %(n)s)'), {n:sent.length}):''}</h5><p>${gettext('Progress is shown on the "Orders" tab.')}</p><div class="d-flex gap-2"><a class="btn btn-sm btn-primary" href="#orders">${gettext('Open orders')}</a><button class="btn btn-sm btn-secondary" data-do="go" data-a="1">${gettext('New selection')}</button></div>`);
  if (!cart.length) return card(`<h5>${gettext('The order is empty')}</h5><button class="btn btn-sm btn-primary" data-do="go" data-a="1">${gettext('Choose a ship')}</button>`);
  const remove = (i,p) => `<td class="text-nowrap">${p.mod?'':`<button class="btn btn-sm btn-secondary me-1" data-do="ship" data-a="${p.id}">${gettext('Edit')}</button>`}<button class="btn btn-sm btn-secondary" data-do="drop" data-a="${i}">${gettext('Remove')}</button></td>`;
  const row = (p,i) => {
    if (p.mod) { const r = module_(p.id); return `<tr><td><img class="rounded me-2" src="${icon(p.id)}" alt=""><b class="${r.made?'':'nomade'}">${esc(r.n)}</b></td><td class="text-body-secondary">${gettext('without a ship')}</td><td>—</td><td class="text-end">${p.count}</td><td><b>—</b></td>${remove(i,p)}</tr>`; }
    const h = hull(p.id), f = fitOf(p), m = picked(p);
    return `<tr><td><img class="rounded me-2" src="${render(h.id)}" alt=""><b>${esc(h.ship)}</b>${f?' · '+esc(f.name):''}</td><td>${m.length?m.map(r=>`${r.made?esc(r.n):`<span class="nomade">${esc(r.n)}</span>`} ×${r.q}${p.count>1?` <b>${fmt(gettext('(total %(n)s)'), {n:money(r.q*p.count)})}</b>`:''}`).join('<br>'):`<span class="text-body-secondary">${gettext('hull only')}</span>`}</td><td>${isk(h.price)}</td><td class="text-end">${p.count}</td><td><b>${isk(h.price*p.count)}</b></td>${remove(i,p)}</tr>`;
  };
  return '<div class="order3">' + (againNote ? `<div class="alert alert-warning py-2">${againNote}</div>` : '') + card(`<div class="table-responsive"><table class="table align-middle mb-0"><thead><tr><th>${gettext('Line item')}</th><th>${gettext('Modules per ship')}</th><th>${gettext('Hull per unit')}</th><th class="text-end">${gettext('Qty')}</th><th>${gettext('Hull total')}</th><th></th></tr></thead><tbody>${cart.map(row).join('')}</tbody></table></div>`)
  + `<div class="mt-3">${card(`${line(gettext('Total for hulls'),total(cart)?isk(total(cart)):'—','fs-5 fw-bold')}
  ${cart.some(p=>p.mod||picked(p).length)?`<div class="small text-body-secondary">${gettext("Modules at the supplier's price.")}</div>`:''}
  <div class="d-flex align-items-center gap-2 mt-2"><label for="xb-due">${gettext('Needed by')}</label><input type="date" class="form-control w-auto" id="xb-due" value="${esc(due)}" data-in="due"></div>
  <div class="mt-3 gap-2" style="display:grid;grid-template-columns:1fr auto 1fr;align-items:center"><button class="btn btn-sm btn-secondary" style="justify-self:start" data-do="go" data-a="1">${gettext('+ Add more')}</button><button class="btn btn-sm btn-success" data-do="confirm">${gettext('Confirm order')}</button><button class="btn btn-sm btn-outline-danger" style="justify-self:end" data-do="clear">${gettext('Clear order')}</button></div>`)}</div></div>`;
}
const leftNote = () => !left ? '' : `<div class="alert alert-warning d-flex flex-wrap align-items-center gap-2 py-2">
  <span class="flex-fill">${fmt(gettext('There is an unsent order from %(at)s: %(n)s items. A new selection will replace it.'), {at:new Date(left.at).toLocaleString(root.dataset.lang||undefined,{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}), n:left.items.length})}
  <span class="d-block small">${left.items.map(p => { const x = p.mod ? module_(p.id) : hull(p.id); return x ? `${esc(p.mod ? x.n : x.ship)} ×${p.count}` : ''; }).filter(Boolean).join(', ')}</span></span>
  <button class="btn btn-sm btn-primary" data-do="leftOpen">${gettext('Open')}</button><button class="btn btn-sm btn-secondary" data-do="leftDrop">${gettext('Discard')}</button></div>`;
const shop = () => leftNote() + (step===1?kindBar():'') + steps() + [page1,page2,page3][step-1]();

// ---- заказы ----
const myQty = o => o.my.reduce((a,t) => a+t.n, 0);
const TAKEN = {t:gettext('Taken'), c:'border border-2 text-body-secondary'};
const PARTLY = {t:gettext('Partly taken'), c:'text-bg-secondary'};
function progress(o) {   // ход заказа целиком, глазами заказчика
  if (!o.taken) return stage(0);
  if (o.free) return PARTLY;
  return o.parts ? stage(Math.min(...o.parts.map(t=>t.st))) : TAKEN;
}
function stateFor(o) {
  if (!S.me.build) return progress(o);
  if (o.my.length) return stage(Math.min(...o.my.map(t=>t.st)));
  if (!o.free) return o.own ? progress(o) : TAKEN;
  return o.taken ? PARTLY : stage(0);
}
// ---- цены модулей ----
const compact = n => { const [d,u] = n>=1e9 ? [1e9,'b'] : n>=1e6 ? [1e6,'m'] : n>=1e3 ? [1e3,'k'] : [1,''];
  return (n/d).toLocaleString('en-US',{maximumFractionDigits:2}) + u; };
const percent = (price,ref) => { if (!price || !ref) return '—'; const p = Math.round((price/ref-1)*100); return `<span class="${p<0?'text-success':p>0?'text-danger':''}">${p>0?'+':''}${p}%</span>`; };
const reference = x => x.market === null ? null : x.market + x.freight;
const priceTable = (head,rows,foot='') => `<table class="table table-sm align-middle mb-0 prices"><thead class="align-bottom"><tr><th>${head}</th><th class="text-end">${gettext('Price')}</th><th class="text-end">JS +<br>logistic</th><th class="text-end">${gettext('Difference')}</th></tr></thead><tbody>${rows}</tbody>${foot}</table>`;
// чек по внесённым модулям: строки на всё количество
function partPrices(mods) {
  if (!mods.length) return '';
  const row = (name,price,ref,cls='') => `<tr class="${cls}"><td>${name}</td><td class="text-end">${compact(price)}</td><td class="text-end">${ref===null?'—':compact(ref)}</td><td class="text-end">${percent(price,ref)}</td></tr>`;
  const known = mods.every(x => reference(x) !== null);
  const sum = f => mods.reduce((a,x) => a + f(x)*x.q, 0);
  const note = x => `<div class="small text-body-secondary">${[SOURCE[x.source]].concat(x.who ? [esc(x.who), FIT_STATUS[x.st]] : []).join(' · ')}</div>`;
  return priceTable(gettext('Modules'), mods.map(x => row(`${esc(x.n)} ×${x.q}${note(x)}`, x.price*x.q, reference(x)===null?null:reference(x)*x.q)).join(''),
    `<tfoot>${row(gettext('Modules total'), sum(x=>x.price), known?sum(reference):null, 'fw-bold')}</tfoot>`);
}
// форма «откуда и почём»: строка на модуль; count=true: своё количество в каждой строке
function supplyForm(fid, lines, count) {
  const q = quotes[fid], mine = typed[fid] || {};
  const head = `<div class="sline small fw-bold border-bottom pb-1"><span class="nm">${gettext('Module')}</span>${count?`<span>${gettext('Pcs')}</span>`:''}<span>${gettext('Source')}</span><span>${gettext('Price per unit')}</span><span class="text-end">JS +<br>logistic</span><span class="text-end">${gettext('Difference')}</span></div>`;
  return `<div class="supply ${count?'counted':''}" data-fid="${fid}">${head}${lines.map(l => {
    const x = q && q[l.ref || l.k], ref = x ? reference(x) : null, v = {n: count === 'ready' ? l.free : '', ...mine[l.k]};
    const source = !l.made ? `<span class="small">${SOURCE.hauled}</span>` : `<select class="form-select form-select-sm" data-in="sup" data-f="source" aria-label="${gettext('Source')}"><option value="">…</option>${Object.entries(SOURCE).map(([k,t])=>`<option value="${k}" ${v.source===k?'selected':''}>${t}</option>`).join('')}</select>`;
    return `<div class="sline border-bottom py-1" data-line="${l.k}" data-ref="${l.ref||l.k}" data-made="${l.made?1:''}" data-free="${l.free}"><span class="nm">${esc(l.n)}${count===true?` <span class="small text-body-secondary text-nowrap">${fmt(gettext('%(n)s free'), {n:l.free})}</span>`:''}</span>
    ${count?stepBox(`placeholder="0" value="${esc(v.n||'')}" data-in="sup" data-f="n" aria-label="${gettext('Pcs')} ${esc(l.n)}"`, 'data-do="bump" data-a="-1"', 'data-do="bump" data-a="1"'):''}${source}<input type="text" class="form-control form-control-sm field text-end" placeholder="${gettext('price')}" value="${esc(v.price||'')}" data-money data-in="sup" data-f="price" aria-label="${gettext('Price')} ${esc(l.n)}"><span class="text-end text-nowrap" ${x&&ref!==null?`title="${fmt(gettext('market %(m)s + logistics %(f)s'), {m:compact(x.market), f:compact(x.freight)})}"`:''}>${!q?'…':ref===null?'—':compact(ref)}</span><span class="text-end" data-role="diff">${percent(parseNumber(v.price||''),ref)}</span></div>`; }).join('')}</div>`;
}
// что набрано в форме; null, если где-то неполно (поля подсвечиваются)
function readForm(fid, count) {
  const result = {}; let bad = 0;
  main.querySelectorAll(`.supply[data-fid="${fid}"] [data-line]`).forEach(row => {
    const get = f => row.querySelector(`[data-f=${f}]`);
    const n = count ? +(get('n').value || 0) : 1;
    const source = row.dataset.made ? get('source').value : 'hauled', price = parseNumber(get('price').value);
    if (count && !n) return;
    if (!source) { get('source').classList.add('is-invalid'); bad++; }
    if (!price) { get('price').classList.add('is-invalid'); bad++; }
    result[row.dataset.line] = {n, source, price};
  });
  if (bad) { showError(gettext('Fill in the marked fields: source and price (e.g. 120m or 1.2b)')); return null; }
  if (!Object.keys(result).length) { showError(gettext('Enter how many are ready')); return null; }
  return result;
}
// «Взято» в строке задачи: плюс берёт за тобой, минус возвращает своё в работе
function takenBox(t,l) {
  const mine = t.working.filter(w => w.ref === l.k).reduce((a,w) => a + w.free, 0), a = `data-a="${t.part}:${l.k}"`;
  if (!l.free && !mine) return money(l.taken);
  return stepBox(`value="${l.taken}" data-min="${l.taken - mine}" data-max="${l.taken + l.free}" aria-label="${gettext('Taken qty')} ${esc(l.n)}" data-in="taken" ${a}`,
    `data-do="take1" ${a} data-b="-1" ${mine?'':'disabled'}`, `data-do="take1" ${a} data-b="1" ${l.free?'':'disabled'}`);
}
async function loadQuote(fid) {
  if (quotes[fid] !== undefined) return;
  quotes[fid] = null;
  const query = 'part=' + fid.slice(1);
  try {
    const response = await fetch(root.dataset.api + 'quote/?' + query, {credentials:'same-origin'});
    if (!response.ok) { delete quotes[fid]; return; }
    quotes[fid] = (await response.json()).quote;
  } catch (e) { delete quotes[fid]; return; }
  if (!main.querySelector(`.supply[data-fid="${fid}"]`)) return;
  const el = document.activeElement, row = el && el.closest ? el.closest('[data-line]') : null;
  const back = row && el.dataset.f ? `.supply[data-fid="${el.closest('.supply').dataset.fid}"] [data-line="${row.dataset.line}"] [data-f=${el.dataset.f}]` : null;
  draw();
  if (back) main.querySelector(back)?.focus();
}

// состав: простой список, как чек, на n кораблей
function receipt(o,n) {
  const row = (a,b,cls='') => `<div class="d-flex justify-content-between gap-4 ${cls}"><span>${a}</span><span class="text-nowrap">${b}</span></div>`;
  if (o.mod) return `<div class="check">${row(`${esc(o.name)} ×${n}`,'')}</div>`;
  return `<div class="check">${row(`${esc(o.name)} ×${n}`, money(o.price*n))}${o.items.map(r=>row(`${esc(r.n)} ×${r.q*n}`,'')).join('')}
    ${row(n>1?gettext('Total for hulls'):gettext('Total for hull'), isk(o.price*n), 'fw-bold border-top mt-1 pt-1')}</div>`;
}
const money_row = (a,b,cls='') => `<div class="d-flex justify-content-between gap-3 ${cls}"><span>${a}</span><span class="text-nowrap">${b}</span></div>`;
const box = body => `<div class="border rounded p-2 mt-3">${body}</div>`;
// взятая часть одним блоком: шапка, корпус, внесённые модули, общий итог
function partBox(o,t,head,tail='',framed=true) {
  const modules = t.mods.reduce((a,x) => a + x.price*x.q, 0), hulls = o.mod ? 0 : o.price*t.n;
  const total = o.mod && !t.mods.length ? '' : money_row(t.complete?gettext('Part total'):gettext('Total so far (not all modules entered)'), isk(hulls+modules), 'fw-bold mt-2');
  return (framed ? box : x => x)(`<div class="d-flex flex-wrap align-items-center gap-2 mb-2">${head}</div>
    ${o.mod ? '' : money_row(`${esc(o.name)} ×${t.n}`, money(hulls), 'mb-2')}${partPrices(t.mods)}${total}${tail}`);
}
// фит в своей части: забрать себе, вносить готовое или вернуть в общие
function fitTools(o,t) {
  // заказ из одних модулей: источник и цена нужны, когда готово и выставляется контракт
  if (o.mod) return t.st === 1 ? `<h6 class="mt-3 mb-2">${gettext('When ready')}</h6>${supplyForm('m'+t.part, [{k:'0', n:`${o.name} ×${t.n}`, made:o.made}], false)}` : '';
  return '';
}
// кто строит: по части на строителя, с ценами
const whoBuilds = (o, list=o.parts) => !list ? '' : list.map(t => partBox(o, t, `<b>${fmt(gettext('%(n)s pcs'), {n:t.n})}</b><span class="flex-fill">${esc(t.who)}</span>${stateBadge(stage(t.st))}`)).join('');
// заказчик: взятые части с ценами и то, что ещё никто не взял
const cardNo = o => `<div class="d-flex flex-wrap align-items-center gap-2 mb-1"><b class="flex-fill">${esc(o.no)} · ${esc(o.name)}</b>${o.own && S.me.order ? `<button class="btn btn-sm btn-secondary" data-do="again" data-a="${esc(o.no)}">${gettext('Order again')}</button>` : ''}</div>`;
const buyerCard = o => card(`${cardNo(o)}${whoBuilds(o)}${o.free ? box(`<h6 class="mb-2">${o.taken?fmt(gettext('Not taken yet: %(n)s pcs'), {n:o.free}):gettext('Nobody has taken it yet')}</h6>${receipt(o,o.free)}`) : ''}`);
// справа только сведение по своей части; всё остальное уже в строке таблицы
function orderCard(o) {
  if (!S.me.build || (o.own && !o.my.length)) return buyerCard(o);
  if (!o.my.length) return '';
  const parts = o.my.map(t => partBox(o, t, `<b class="flex-fill">${fmt(gettext('Your part: %(n)s pcs'), {n:t.n})}</b><span class="badge state text-bg-${BADGE[t.st]}">${STATUS[t.st]}</span>${t.st<3?`<button class="btn btn-sm btn-secondary" data-do="advance" data-a="${t.part}" data-b="${t.st}">${NEXT[t.st]}</button>`:''}`, fitTools(o,t) + (t.task ? `<div class="mt-2">${taskTable(t.task, false)}</div>` : ''), o.my.length > 1)).join('');
  const rest = o.own ? o.parts.filter(t => !t.me) : [];
  const others = rest.length ? `<h6 class="mt-3 mb-0">${gettext('Who else is building your order')}</h6>${whoBuilds(o,rest)}` : '';
  return card(cardNo(o) + parts + others);
}
// «Взято» в строке заказа: плюс берёт корпус в стройку, минус возвращает свой нетронутый
function hullBox(o) {
  const back = o.back || 0, a = `data-a="${esc(o.no)}"`;
  if (!S.me.build || (!o.free && !back)) return money(o.taken);
  return stepBox(`value="${o.taken}" data-min="${o.taken - back}" data-max="${o.taken + o.free}" aria-label="${gettext('Taken qty')}" data-in="taken" data-kind="hull" ${a}`,
    `data-do="hull1" ${a} data-b="-1" ${back?'':'disabled'}`, `data-do="hull1" ${a} data-b="1" ${o.free?'':'disabled'}`);
}
// вкладки заказов: все, я заказал, я строю
// выполненное уходит в «Архив»; у обычного игрока только «Я заказал» и «Архив»
// старый заказ заново: что из него ещё есть в витрине
const AGAIN = {ok:{key:'ok', t:gettext('current'), c:'text-bg-success'}, changed:{key:'changed', t:gettext('fit changed'), c:'text-bg-warning'}, old:{key:'old', t:gettext('outdated'), c:'text-bg-secondary'}};
function againPlan(o) {
  if (o.mod) return module_(o.id) ? {state:AGAIN.ok, line:{id:o.id, mod:true, count:o.qty}} : {state:AGAIN.old};
  const h = hull(o.id); if (!h) return {state:AGAIN.old};
  const f = h.fits.find(f => f.name === o.fit) || null, rows = offer(f), sel = {};
  let changed = !!o.fit && !f;
  (o.items || []).forEach(i => { const r = rows.find(r => r.id === i.id); if (r) sel[r.k] = Math.min(i.q, r.q); else changed = true; });
  return {state: changed ? AGAIN.changed : AGAIN.ok, line:{id:h.id, mod:false, fit:f ? f.id : (h.fits[0] ? h.fits[0].id : null), sel:f ? sel : {}, count:o.qty}};
}
const ORDER_TABS = [['all',gettext('Alliance orders'), o => !o.done, 1], ['build',gettext('I am building'), o => !o.done && o.my.length > 0, 1], ['own',gettext('I ordered'), o => !o.done && o.own], ['done',gettext('Archive'), o => o.done]];
const orderTabs = () => ORDER_TABS.filter(t => S.me.build || !t[3]);
const tabNow = () => orderTabs().some(t => t[0] === tabQ) ? tabQ : orderTabs()[0][0];
const inTab = (o,k) => orderTabs().find(t => t[0] === k)[2](o);
const found = o => !query || `${o.no} ${o.name} ${stateFor(o).t}`.toLowerCase().includes(query.toLowerCase());
function ordersView() {
  const build = S.me.build;
  const list = S.orders.filter(o => inTab(o, tabNow()));
  const sel = list.find(o => o.no === pickedNo) || list[0]; pickedNo = sel ? sel.no : null;
  const columns = [[gettext('Order number')],[gettext('Status')],[gettext('Item')],[gettext('Customer')],[gettext('Qty'),1],[gettext('Taken qty'),2]].concat(build?[[gettext('Free'),1]]:[], [[gettext('Hull per unit'),1],[gettext('Needed by')]]);
  const rows = list.map(o => `<tr class="main ${o===sel?'sel':''}" data-do="pick" data-a="${esc(o.no)}" data-no="${esc(o.no)}" ${found(o)?'':'hidden'}><td class="fw-bold text-nowrap">${esc(o.no)}</td><td>${stateBadge(tabNow()==='done' && o.own && S.me.order ? againPlan(o).state : stateFor(o))}</td>
    <td><div class="d-flex align-items-center"><img class="rounded me-2" src="${pic(o.id,o.mod)}" alt=""><b>${esc(o.name)}</b></div></td>
    <td>${o.who?esc(o.who):''}</td><td class="text-end">${money(o.qty)}</td><td class="text-center">${hullBox(o)}</td>${build?`<td class="text-end fw-bold">${money(o.free)}</td>`:''}
    <td class="text-end text-nowrap">${o.mod?'—':money(o.price)}</td><td>${o.due}</td></tr>`).join('');
  const tabs = `<ul class="nav nav-tabs mb-3">${orderTabs().map(([k,t])=>`<li class="nav-item"><button class="nav-link ${tabNow()===k?'active':''}" data-do="tabQ" data-a="${k}">${t} <span class="badge text-bg-secondary">${S.orders.filter(o=>inTab(o,k)).length}</span></button></li>`).join('')}</ul>`;
  return `${tabs}<input type="search" class="form-control mb-3" style="max-width:520px" placeholder="${gettext('Order number, item or status')}" aria-label="${gettext('Order search')}" value="${esc(query)}" data-in="search">
  <div class="d-flex flex-wrap align-items-start gap-3"><div class="card board"><div class="card-body table-responsive"><table class="table table-hover align-middle mb-0"><thead><tr>${columns.map(([c,r])=>`<th ${r?`class="${r===2?'text-center':'text-end'}"`:''}>${c}</th>`).join('')}</tr></thead><tbody>
  ${rows||`<tr><td colspan="${columns.length}" class="text-body-secondary">${gettext('No orders.')}</td></tr>`}</tbody></table></div></div>${sel&&orderCard(sel)?`<div class="ocard">${orderCard(sel)}</div>`:''}</div>`;
}

// ---- фиты: задачи сборщиков, по номеру заказа ----
const sum = (list,f) => list.reduce((a,x) => a + x[f], 0);
// суммарно по всем задачам: чтобы варить одной партией
function fitTotals() {
  const all = new Map();
  S.fits.forEach(t => t.lines.forEach(l => { const r = all.get(l.n) || {n:l.n, need:0, taken:0, free:0, mine:0};
    for (const f of ['need','taken','free','mine']) r[f] += l[f]; all.set(l.n, r); }));
  const list = [...all.values()].filter(r => tabQ==='all' || r.mine).sort((a,b) => a.n.localeCompare(b.n));
  if (!list.length) return '';
  return `<div class="card mb-3 totals"><div class="card-body table-responsive"><h6>${gettext('Totals by module')}</h6><table class="table table-sm align-middle mb-0"><thead><tr><th>${gettext('Module')}</th><th class="text-end">${gettext('Needed')}</th><th class="text-end">${gettext('Taken qty')}</th><th class="text-end">${gettext('Free')}</th><th class="text-end">${gettext('Yours')}</th></tr></thead><tbody>
  ${list.map(r => `<tr><td>${esc(r.n)}</td><td class="text-end">${money(r.need)}</td><td class="text-end">${money(r.taken)}</td><td class="text-end fw-bold">${money(r.free)}</td><td class="text-end">${r.mine?money(r.mine):''}</td></tr>`).join('')}</tbody></table></div></div>`;
}
const taskInfo = t => [t.to ? fmt(gettext('contract: %(who)s'), {who:esc(t.to)}) : '', t.due && t.due !== '—' ? fmt(gettext('needed by %(d)s'), {d:t.due}) : ''].filter(Boolean).join(' · ');
// своё в работе: откуда и цена в той же строке, правее
function readyCells(t,w) {
  const fid = 'f'+t.part, q = quotes[fid], x = q && q[w.ref], ref = x ? reference(x) : null, v = (typed[fid]||{})[w.k] || {};
  const source = !w.made ? SOURCE.hauled : `<select class="form-select form-select-sm" data-in="sup" data-f="source" aria-label="${gettext('Origin')}"><option value="">…</option>${Object.entries(SOURCE).map(([k,n])=>`<option value="${k}" ${v.source===k?'selected':''}>${n}</option>`).join('')}</select>`;
  return `<td class="work">${source}</td>
    <td><input type="text" class="form-control form-control-sm field price text-end" placeholder="${gettext('price')}" value="${esc(v.price||'')}" data-money data-in="sup" data-f="price" aria-label="${gettext('Price')} ${esc(w.n)}"></td>
    <td class="text-end" ${ref!==null?`title="${fmt(gettext('market %(m)s + logistics %(f)s'), {m:compact(x.market), f:compact(x.freight)})}"`:''}>${!q?'…':ref===null?'—':compact(ref)}</td><td class="text-end" data-role="diff">${percent(parseNumber(v.price||''),ref)}</td>`;
}
// модули по строкам: в «Фитах» у сборщика и в своей части у строителя корабля (sent=false: сданное он видит в чеке части)
function taskTable(t, sent=true) {
  const busy = t.working.length > 0;
  const rows = t.lines.map(l => { const mine = t.working.filter(w => w.ref === l.k);
    return (mine.length ? mine : [null]).map((w,i) => `<tr ${w?`data-line="${w.k}" data-ref="${w.ref}" data-made="${w.made?1:''}" data-free="${w.free}"`:''}>${i ? '<td colspan="4"></td>'
      : `<td>${esc(l.n)}</td><td class="text-end">${money(l.need)}</td><td class="text-center">${takenBox(t,l)}</td><td class="text-end fw-bold">${money(l.free)}</td>`}${!busy?'':w?readyCells(t,w):'<td class="work"></td><td></td><td></td><td></td>'}</tr>`).join(''); }).join('');
  const head = `<th class="text-end">${gettext('Needed')}</th><th class="text-center">${gettext('Taken qty')}</th><th class="text-end">${gettext('Free')}</th>`
    + (busy ? `<th class="work">${gettext('Origin')}</th><th class="text-end">${gettext('Price per unit')}</th><th class="text-end">JS + logistic</th><th class="text-end">${gettext('Difference')}</th>` : '');
  const ready = busy ? `<div class="d-flex justify-content-end mt-2"><button class="btn btn-sm btn-primary" data-do="fitReady" data-a="${t.part}">${FIT_NEXT[1]}</button></div>` : '';
  const done = [2,3].map(st => { const list = t.my.filter(x => x.st === st); if (!list.length) return '';
    return `<div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mt-3 mb-1"><b>${st===2?gettext('Your contract is with the builder'):gettext('Accepted by the builder')}</b>${st<3?`<button class="btn btn-sm btn-secondary" data-do="fitAccept" data-a="${t.part}">${FIT_NEXT[st]}</button>`:''}</div>${partPrices(list.map(x => ({...x, st:undefined})))}`; }).join('');
  return `<div class="table-responsive task"><table class="table table-sm align-middle mb-0 text-nowrap ${busy?'supply':''}" ${busy?`data-fid="f${t.part}"`:''}><thead><tr><th>${gettext('Module')}</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    ${ready}${sent?done:''}`;
}
const taskCard = t => `<div class="card mb-3 task"><div class="card-body"><div class="mb-1"><b class="me-2">${esc(t.no)}</b><span class="small text-body-secondary">${taskInfo(t)}</span></div>${taskTable(t)}</div></div>`;
// готовое к контракту: строки, где вписаны откуда и цена; уходит всё взятое в этой строке
function readReady(part) {
  const result = {}; let bad = 0;
  main.querySelectorAll(`.supply[data-fid="f${part}"] tr[data-line]`).forEach(row => {
    const select = row.querySelector('[data-f=source]'), input = row.querySelector('[data-f=price]');
    const source = select ? select.value : 'hauled', price = parseNumber(input.value);
    if ((!select || !select.value) && !input.value.trim()) return;
    if (!source) { select.classList.add('is-invalid'); bad++; }
    if (!price) { input.classList.add('is-invalid'); bad++; }
    result[row.dataset.line] = {n:+row.dataset.free, source, price};
  });
  if (bad) { showError(gettext('Fill in the marked fields: origin and price')); return null; }
  if (!Object.keys(result).length) { showError(gettext('Enter origin and price for the ready modules')); return null; }
  return result;
}
function fitsView() {
  const list = S.fits.filter(t => tabQ==='all' || t.my.length);
  const tabs = `<ul class="nav nav-tabs mb-3">${[['all',gettext('All tasks')],['mine',gettext('Mine')]].map(([k,n])=>`<li class="nav-item"><button class="nav-link ${tabQ===k?'active':''}" data-do="tabQ" data-a="${k}">${n} <span class="badge text-bg-secondary">${S.fits.filter(t=>k==='all'||t.my.length).length}</span></button></li>`).join('')}</ul>`;
  return `${tabs}${list.length>1?fitTotals():''}${list.map(taskCard).join('') || card(gettext('No tasks.'))}`;
}

// ---- управление ----
// принимает 2 200 000 000, 2.2b, 62m
function parseNumber(v) {
  const m = v.replace(/\s/g,'').replace(',','.').match(/^(\d+(?:\.\d+)?)([bm]?)$/i);
  return m ? Math.round(m[1]*({b:1e9,m:1e6}[m[2].toLowerCase()]||1)) : null;
}
const field = (id,value,cls,width,sum) => `<input ${sum?'data-money':''} class="form-control form-control-sm field ${cls}" id="${id}" value="${esc(value)}" style="width:${width}px" data-in="dirty">`;
function manageView() {
  // четыре группы рядом, у каждой своя шапка
  const group = k => `<div><div class="fw-bold mb-1">${TITLE[k]}</div><table class="table table-sm align-middle mb-0 manage"><thead><tr><th>${gettext('Ship')}</th><th class="text-end">${gettext('Price, ISK')}</th><th>${gettext('Note')}</th><th class="text-center">${gettext('On sale')}</th></tr></thead><tbody>
    ${S.prices.filter(p=>p.kind===k).map(p=>`<tr><td class="text-nowrap"><img class="rounded me-1" src="${render(p.id,64)}" alt=""><b>${esc(p.ship)}</b></td>
      <td>${field('xb-hp'+p.id,money(p.price),'text-end',118,true)}</td><td>${field('xb-hn'+p.id,p.note,'',90)}</td>
      <td class="text-center"><input class="form-check-input" type="checkbox" id="xb-hs${p.id}" ${p.on?'checked':''} data-in="dirty"></td></tr>`).join('')}</tbody></table></div>`;
  // новый корабль прямо отсюда: только администратору
  const addHull = () => !S.hull_add ? '' : `<div class="d-flex flex-wrap align-items-center gap-2 mt-3 pt-3 border-top"><span>${gettext('Add a ship')}</span>
    <input class="form-control form-control-sm field" id="xb-nn" style="width:200px" placeholder="${gettext('name in English')}" aria-label="${gettext('Ship')}">
    <select class="form-select form-select-sm field" id="xb-nk" style="width:auto" aria-label="${gettext('Format')}">${KINDS.map(k=>`<option value="${k}">${TITLE[k]}</option>`).join('')}</select>
    <input data-money class="form-control form-control-sm field text-end" id="xb-np" style="width:118px" placeholder="${gettext('price')}" aria-label="${gettext('Price, ISK')}">
    <button class="btn btn-sm btn-primary" data-do="addHull">${gettext('Add')}</button></div>`;
  const hulls = () => (!S.prices.length ? `<span class="text-body-secondary">${gettext('No hulls: they are added in "Admin", section "Construction, orders".')}</span>`
    : `<div class="d-flex flex-wrap align-items-start gap-4">${KINDS.filter(k=>S.prices.some(p=>p.kind===k)).map(group).join('')}</div>`) + addHull();
  const modules = () => `<div class="d-flex flex-wrap align-items-center gap-2 mb-3"><span>${gettext('On the ship page offer modules from')}</span>${field('xb-heavy',S.heavy,'text-end',100)}<span>${gettext('m³ per unit')}</span></div>
    <div class="d-flex flex-wrap align-items-center gap-2"><span>${gettext('Logistics in "JS + logistic"')}</span>${field('xb-freight',money(S.freight),'text-end',120,true)}<span>${gettext('ISK per m³')}</span></div>
    <div class="d-flex flex-wrap align-items-center gap-2 mt-3"><span>${gettext('Our market')}</span>${field('xb-title',S.local.title,'',230).replace('<input ','<input placeholder="'+gettext('Name')+'" ')}${S.local.list.length ? `<select class="form-select form-select-sm field" id="xb-local" style="width:300px" data-in="dirty"><option value="">—</option>${S.local.list.map(x=>`<option value="${x.id}" ${x.id===S.local.id?'selected':''}>${esc(x.n)}</option>`).join('')}</select>` : field('xb-local',S.local.id,'text-end',170).replace('<input ','<input inputmode="numeric" placeholder="'+gettext('Structure ID')+'" ')}<span>${gettext('character with token')}</span>${field('xb-who',S.local.who,'',170)}</div>
    <div class="small text-body-secondary mt-1">${esc(S.local.note)}</div>`;
  const pills = `<div class="d-flex flex-wrap gap-2 mb-3">${[['hulls',gettext('Hulls')],['modules',gettext('Modules')]].concat(S.me.admin ? [['records',gettext('Records')]] : []).map(([k,t])=>`<button class="${pill(section===k)}" data-do="section" data-a="${k}">${t}</button>`).join('')}</div>`;
  if (section === 'records' && S.me.admin) return pills + recordsView();
  return pills + `
  <div class="card" style="width:fit-content;max-width:100%"><div class="card-body overflow-auto">${section==='hulls'?hulls():modules()}</div>
  <div class="card-footer position-sticky bottom-0 bg-body d-flex align-items-center gap-3 py-3"><button class="btn btn-sm btn-success" data-do="save">${gettext('Save')}</button><span id="xb-saved">${saved?gettext('Saved'):''}</span></div></div>`;
}
// ---- записи: все заказы одним списком, удаление ненужных (только администратор) ----
const REC = {new:[gettext('New'),'danger'], work:[gettext('In progress'),'warning'], done:[gettext('Accepted'),'success']};
const recDate = d => d ? `${d.slice(8,10)}.${d.slice(5,7)}.${d.slice(0,4)}` : '—';
const recShown = r => (recSt === 'all' || r.status === recSt) && `${r.no} ${r.who} ${r.name}`.toLowerCase().includes(recQ.toLowerCase());
const recChosen = () => S.records.filter(r => recSel.has(r.no));
function recordsView() {
  recSel = new Set([...recSel].filter(n => S.records.some(r => r.no === n && recShown(r))));
  const rows = S.records.map(r => `<tr data-rec="${esc(r.no)}" ${recShown(r)?'':'hidden'}>
    <td><input class="form-check-input" type="checkbox" ${recSel.has(r.no)?'checked':''} data-do="recTick" data-a="${esc(r.no)}" aria-label="${esc(r.no)}"></td>
    <td class="text-nowrap fw-bold">${esc(r.no)}</td><td class="text-nowrap">${recDate(r.at)}</td><td>${esc(r.who)}</td><td>${esc(r.name)}</td>
    <td class="text-end text-nowrap">${r.taken} / ${r.qty}</td>
    <td><span class="badge state text-bg-${REC[r.status][1]}">${REC[r.status][0]}</span></td></tr>`).join('');
  return `<div class="card" style="width:fit-content;max-width:100%"><div class="card-body overflow-auto">
    <div class="d-flex flex-wrap align-items-center gap-3 mb-2"><span class="fw-bold flex-fill">${gettext('ALL ORDERS')}</span><span id="xb-recn"></span>
      <button class="btn btn-sm btn-danger" id="xb-recdel" data-do="recAsk" disabled>${gettext('Delete checked')}</button></div>
    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <input type="search" class="form-control form-control-sm field" style="width:300px" placeholder="${gettext('Order number, customer or item')}" aria-label="${gettext('Order search')}" value="${esc(recQ)}" data-in="recFind">
      <select class="form-select form-select-sm field" style="width:auto" aria-label="${gettext('Status')}" data-in="recStatus">${[['all',gettext('All')],['new',REC.new[0]],['work',REC.work[0]],['done',REC.done[0]]].map(([k,t])=>`<option value="${k}" ${recSt===k?'selected':''}>${t}</option>`).join('')}</select></div>
    <div id="xb-recask" class="alert alert-danger py-2" hidden></div>
    ${recMsg ? `<div class="alert alert-success py-2">${esc(recMsg)}</div>` : ''}
    ${S.records.length ? `<table class="table table-sm align-middle mb-0 manage"><thead><tr><th><input class="form-check-input" type="checkbox" data-do="recAll" aria-label="${gettext('All')}"></th><th>${gettext('Order')}</th><th>${gettext('Date')}</th><th>${gettext('Customer')}</th><th>${gettext('Item')}</th><th class="text-end">${gettext('Taken')}</th><th>${gettext('Status')}</th></tr></thead><tbody>${rows}</tbody></table>`
      : `<span class="text-body-secondary">${gettext('No orders yet')}</span>`}</div></div>`;
}
// после любой отметки: счётчик, кнопка, галочка «все» и закрытое подтверждение
function recSync() {
  const n = recSel.size, shown = S.records.filter(recShown);
  document.getElementById('xb-recn').textContent = n ? fmt(gettext('Checked: %(n)s'), {n}) : '';
  document.getElementById('xb-recdel').disabled = !n;
  const all = main.querySelector('[data-do=recAll]'); if (all) { all.checked = !!shown.length && shown.every(r => recSel.has(r.no)); }
  document.getElementById('xb-recask').hidden = true;
}
function recFilter() {
  S.records.forEach(r => { const tr = main.querySelector(`tr[data-rec="${CSS.escape(r.no)}"]`); if (!tr) return; tr.hidden = !recShown(r);
    if (tr.hidden) { recSel.delete(r.no); tr.querySelector('input').checked = false; } });
  recSync();
}
// ---- доска: личные заметки администратора, карточки по разделам ----
const kbStamp = iso => iso ? `${iso.slice(8,10)}.${iso.slice(5,7)}.${iso.slice(0,4)} ${iso.slice(11,16)}` : '';
const kbCard = c => `<div class="kb-card" data-card="${c.id}">
  <div class="d-flex align-items-start gap-1"><span class="kb-grip" title="${gettext('Drag')}">⋮⋮</span><span class="kb-num">#${c.id}</span>
    <textarea class="kb-title" rows="1" data-kb="title" data-a="${c.id}" aria-label="${gettext('Card')}">${esc(c.title)}</textarea>
    <button class="btn btn-sm kb-x" data-do="kbDelCard" data-a="${c.id}" title="${gettext('Delete')}">×</button></div>
  <textarea class="kb-notes" rows="1" data-kb="notes" data-a="${c.id}" placeholder="${gettext('Note…')}" aria-label="${gettext('Note')}">${esc(c.notes)}</textarea>
  <div class="kb-date">${gettext('created')} ${kbStamp(c.at)}${c.upd !== c.at ? ` · ${gettext('changed')} ${kbStamp(c.upd)}` : ''}</div></div>`;
const kbColumn = col => `<div class="kb-col" data-col="${col.id}">
  <div class="d-flex align-items-center gap-1 mb-2"><input class="kb-colname" data-kb="colname" data-a="${col.id}" value="${esc(col.name)}" aria-label="${gettext('Section name')}">
    <span class="text-body-secondary small">${col.cards.length || ''}</span>
    <button class="btn btn-sm kb-x" data-do="kbDelCol" data-a="${col.id}" title="${gettext('Delete the section')}" ${col.cards.length?'disabled':''}>×</button></div>
  <div class="d-flex gap-1 mb-2"><input class="form-control form-control-sm" placeholder="${gettext('+ card')}" aria-label="${gettext('New card')}" data-enter="kbAddCard" data-a="${col.id}" maxlength="200">
    <button class="btn btn-sm btn-primary" data-do="kbAddCard" data-a="${col.id}">+</button></div>
  <div class="kb-cards" data-col="${col.id}">${col.cards.map(kbCard).join('')}</div></div>`;
function boardView() {
  return `<div class="kb d-flex gap-3 align-items-start overflow-auto pb-3">${S.board.map(kbColumn).join('')}
    <div class="kb-col kb-add"><input class="form-control form-control-sm" placeholder="${gettext('+ add a section')}" aria-label="${gettext('New section')}" data-enter="kbAddCol" maxlength="60"></div></div>`;
}
const kbFit = el => { el.style.height = 'auto'; el.style.height = el.scrollHeight + 2 + 'px'; };
// запись по порядку, без перерисовки: курсор и набранное остаются на месте
let kbQueue = Promise.resolve();
function kbSend(body) {
  kbQueue = kbQueue.then(async () => {
    try {
      const r = await fetch(root.dataset.api + 'board/', {method:'POST', credentials:'same-origin', body:JSON.stringify(body),
        headers:{'Content-Type':'application/json', 'X-CSRFToken':root.querySelector('[name=csrfmiddlewaretoken]').value}});
      const data = await r.json();
      if (data.state) S.board = data.state.board;
      if (!r.ok) showError(data.error || gettext('Something went wrong'));
      return r.ok;
    } catch (e) { showError(gettext('The server did not respond. Reload the page.')); return false; }
  });
  return kbQueue;
}
const kbSave = () => kbSend({op:'layout', columns:[...main.querySelectorAll('.kb-col[data-col] .kb-cards')].map(z => ({id:+z.dataset.col, cards:[...z.querySelectorAll('.kb-card')].map(c => +c.dataset.card)}))});
let kbDrag = null;
main.addEventListener('mousedown', e => { const g = e.target.closest('.kb-grip'); if (g) g.closest('.kb-card').draggable = true; });
main.addEventListener('mouseup', () => main.querySelectorAll('.kb-card[draggable]').forEach(c => c.removeAttribute('draggable')));
main.addEventListener('dragstart', e => { const c = e.target.closest && e.target.closest('.kb-card'); if (!c) return; kbDrag = c; c.classList.add('kb-drag'); e.dataTransfer.setData('text/plain', c.dataset.card); });
main.addEventListener('dragover', e => { const zone = kbDrag && e.target.closest('.kb-cards'); if (!zone) return; e.preventDefault();
  let after = null, best = -Infinity;
  zone.querySelectorAll('.kb-card:not(.kb-drag)').forEach(c => { const b = c.getBoundingClientRect(), off = e.clientY - b.top - b.height / 2; if (off < 0 && off > best) { best = off; after = c; } });
  zone.insertBefore(kbDrag, after); });
main.addEventListener('dragend', () => { if (!kbDrag) return; kbDrag.classList.remove('kb-drag'); kbDrag.removeAttribute('draggable'); kbDrag = null; kbSave(); });
// правка текста: сохраняется, когда уходишь из поля
main.addEventListener('change', e => { const el = e.target, k = el.dataset.kb; if (!k) return;
  if (k === 'colname') { if (!el.value.trim()) { const col = S.board.find(c => c.id === +el.dataset.a); el.value = col ? col.name : ''; return; } kbSend({op:'namecol', id:+el.dataset.a, name:el.value}); }
  else { if (k === 'title' && !el.value.trim()) { const c = S.board.flatMap(x => x.cards).find(x => x.id === +el.dataset.a); el.value = c ? c.title : ''; kbFit(el); return; } kbSend({op:'card', id:+el.dataset.a, [k]:el.value}); } });
main.addEventListener('input', e => { if (e.target.dataset.kb === 'title' || e.target.dataset.kb === 'notes') kbFit(e.target); });
main.addEventListener('keydown', e => { const el = e.target;
  if (e.key === 'Enter' && el.dataset.enter) { e.preventDefault(); DO[el.dataset.enter](el.dataset.a, null, el); }
  else if (e.key === 'Enter' && el.dataset.kb === 'title') { e.preventDefault(); el.blur(); } });
async function save() {
  let bad = 0;
  const read = id => { const el = document.getElementById(id), n = parseNumber(el.value); el.classList.toggle('is-invalid', n===null); if (n===null) bad++; return n; };
  const body = section === 'modules' ? {heavy: read('xb-heavy'), freight: read('xb-freight'), local: document.getElementById('xb-local').value.trim(), title: document.getElementById('xb-title').value.trim(), who: document.getElementById('xb-who').value.trim()} : {hulls: S.prices.map(p => ({id:p.id, price:read('xb-hp'+p.id),
    note:document.getElementById('xb-hn'+p.id).value, on:document.getElementById('xb-hs'+p.id).checked}))};
  if (bad) { document.getElementById('xb-saved').textContent = gettext('Could not read the number in the marked fields'); return; }
  if (await call('settings/', body)) { saved = true; draw(); }
}

// ---- действия ----
const go = n => { if (n !== step) history.pushState({xbstep: n}, ''); step = n; sent = []; againNote = ''; draw(); main.closest('.overflow-auto')?.scrollTo(0,0); };
function setSel(i,n) { const r = offer(fitOf(draft))[i]; n = Math.min(r.q, Math.max(0,n)); if (n) draft.sel[r.k] = n; else delete draft.sel[r.k]; return {r,n}; }
const DO = {
  go: a => go(+a),
  // старый заказ в корзину: тот же корабль, фит и модули, насколько они ещё есть в витрине
  again: a => {
    const plan = againPlan(S.orders.find(o => o.no === a));
    if (!plan.line) return showError(plan.state.t);
    const at = plan.line.mod ? -1 : inCart(plan.line.id);
    if (at >= 0) cart[at] = plan.line; else cart.push(plan.line);
    againNote = plan.state.key === 'changed' ? plan.state.t : '';
    keep(); location.hash = '#shop'; step = 3; draw();
  },
  leftOpen: () => { cart = left.items; left = null; tidy(); go(3); },
  leftDrop: () => { left = null; localStorage.removeItem(CART); draw(); },
  kind: a => { kind = a; draw(); },
  // корабль, уже лежащий в заказе, открывается для правки, а не добавляется вторым
  ship: a => { const h = hull(+a), at = inCart(h.id);
    draft = at >= 0 ? JSON.parse(JSON.stringify(cart[at])) : {id:h.id, mod:false, fit:h.fits[0]?h.fits[0].id:null, sel:{}, count:1};
    go(2); },
  fit: a => { draft.fit = +a; draft.sel = {}; draw(); },
  toggle: a => { const r = offer(fitOf(draft))[+a]; setSel(+a, draft.sel[r.k]?0:r.q); draw(); },
  qty: (a,b) => { const r = offer(fitOf(draft))[+a]; setSel(+a, (draft.sel[r.k]||0) + +b); draw(); },
  pickAll: () => { draft.sel = Object.fromEntries(offer(fitOf(draft)).map(r=>[r.k,r.q])); draw(); },
  pickNone: () => { draft.sel = {}; draw(); },
  count: a => { draft.count = Math.max(1, draft.count + +a); draw(); },
  add: () => { const at = inCart(draft.id); if (at >= 0) cart[at] = draft; else cart.push(draft); draft = null; keep(); go(3); },
  clear: () => { cart = []; draft = null; keep(); draw(); },
  drop: a => { cart.splice(+a,1); keep(); draw(); },
  fmt: a => { modFmt = a; draw(); },
  mod: (a,b) => { const n = Math.max(0,(modSel.get(+a)||0) + +b); if (n) modSel.set(+a,n); else modSel.delete(+a); draw(); },
  addMods: () => { S.modules.forEach(r => { const n = modSel.get(r.id); if (n) cart.push({id:r.id, mod:true, count:n}); }); modSel = new Map(); keep(); go(3); },
  confirm: async () => { const data = await call('order/', {cart, due}); if (data) { sent = data.numbers; cart = []; due = ''; keep(); draw(); } },
  tabQ: a => { tabQ = a; draw(); },
  pick: a => { pickedNo = a; draw(); },
  // − и + у поля без своего пересчёта: меняем число и сообщаем о наборе
  bump: (a,b,el) => { const input = el.parentElement.querySelector('input'); input.value = Math.max(0, (+input.value||0) + +a) || (input.id ? 1 : ''); input.dispatchEvent(new Event('input', {bubbles:true})); },
  take1: (a,b) => takeBy(a, +b),
  hull1: (a,b) => hullBy(a, +b),
  fitReady: async a => {
    const lines = readReady(+a); if (!lines) return;
    if (await call('fitadvance/', {part:+a, st:1, lines})) { delete typed['f'+a]; draw(); }
  },
  fitAccept: async a => { if (await call('fitadvance/', {part:+a, st:2})) draw(); },
  advance: async (a,b) => {
    const body = {part:+a, st:+b};
    if (main.querySelector(`.supply[data-fid="m${a}"]`)) { body.lines = readForm('m'+a, false); if (!body.lines) return; }
    if (await call('advance/', body)) { delete typed['m'+a]; draw(); }
  },
  kbAddCol: (a,b,el) => { const name = (el || main.querySelector('[data-enter=kbAddCol]')).value.trim(); if (!name) return;
    kbSend({op:'addcol', name}).then(ok => ok && draw()); },
  kbAddCard: (a,b,el) => { const input = main.querySelector(`input[data-enter=kbAddCard][data-a="${a}"]`), title = input.value.trim(); if (!title) return;
    kbSend({op:'addcard', column:+a, title}).then(ok => ok && draw()); },
  kbDelCol: a => kbSend({op:'delcol', id:+a}).then(() => draw()),
  // удаление карточки в два нажатия: первое только спрашивает
  kbDelCard: (a,b,el) => { if (el.dataset.sure) return kbSend({op:'delcard', id:+a}).then(() => draw());
    el.dataset.sure = 1; el.textContent = gettext('sure?'); setTimeout(() => { delete el.dataset.sure; el.textContent = '×'; }, 3000); },
  section: a => { section = a; saved = false; recMsg = ''; draw(); },
  recTick: (a,b,el) => { if (el.checked) recSel.add(a); else recSel.delete(a); recMsg = ''; recSync(); },
  recAll: (a,b,el) => { S.records.filter(recShown).forEach(r => { if (el.checked) recSel.add(r.no); else recSel.delete(r.no); });
    main.querySelectorAll('tr[data-rec] input[type=checkbox]').forEach(c => c.checked = recSel.has(c.closest('tr').dataset.rec)); recMsg = ''; recSync(); },
  // подтверждение показывает, что именно пропадёт; работа, уже начатая строителями, названа отдельно
  recAsk: () => { const list = recChosen(); if (!list.length) return;
    const sum = k => list.reduce((x, r) => x + r[k], 0), box = document.getElementById('xb-recask');
    box.innerHTML = `<div class="mb-2"><b>${fmt(gettext('Delete %(n)s orders for good?'), {n:list.length})}</b> ${fmt(gettext('They hold %(p)s parts taken by builders, %(s)s module lines; contracts already issued: %(c)s. This cannot be undone.'), {p:sum('parts'), s:sum('supplies'), c:sum('contracts')})}</div>
      <button class="btn btn-sm btn-danger me-2" data-do="recYes">${gettext('Yes, delete')}</button><button class="btn btn-sm btn-secondary" data-do="recNo">${gettext('Cancel')}</button>`;
    box.hidden = false; box.scrollIntoView({block:'nearest'}); },
  recNo: () => { document.getElementById('xb-recask').hidden = true; },
  recYes: async () => { const data = await call('delorders/', {numbers:[...recSel]}); if (!data) return;
    recSel.clear(); recMsg = fmt(gettext('Deleted orders: %(n)s'), {n:data.deleted}); draw(); },
  addHull: async () => {
    const name = document.getElementById('xb-nn'), price = document.getElementById('xb-np'), n = parseNumber(price.value);
    name.classList.toggle('is-invalid', !name.value.trim()); price.classList.toggle('is-invalid', n === null);
    if (!name.value.trim() || n === null) return;
    if (await call('addhull/', {name:name.value.trim(), kind:document.getElementById('xb-nk').value, price:n})) draw();
  },
  save,
};
async function takeBy(a, d) {
  const [part, line] = a.split(':');
  if (d && await call('fitstep/', {part:+part, line, d})) { delete quotes['f'+part]; draw(); }
}
async function hullBy(no, d) { if (d && await call('hullstep/', {no, d})) draw(); }
const digits = el => el.value.replace(/\D/g,'').slice(0,7);
const IN = {
  // набор с клавиатуры: правим только строку и итог, чтобы не сбить курсор и следующий щелчок
  typeQty: el => {
    const d = digits(el), {r,n} = setSel(+el.dataset.a, +d||0); el.value = d ? n : '';
    const row = el.closest('.li');
    row.classList.toggle('on', !!n); row.classList.toggle('part', !!n && n < r.q); row.querySelector('input[type=checkbox]').checked = !!n;
    row.querySelector('[data-role=dec]').disabled = !n; row.querySelector('[data-role=inc]').disabled = n >= r.q;
    row.querySelector('[data-role=vol]').textContent = rowVol(r,n);
    if (draft.count > 1) row.querySelector('[data-role=total]').textContent = rowTotal(r,n);
    document.getElementById('xb-totals').innerHTML = totals(draft); document.getElementById('xb-grand').innerHTML = grand(draft);
  },
  typeCount: el => {
    const d = digits(el).slice(0,6), was = draft.count > 1; el.value = d; draft.count = Math.max(1,+d||1);
    if (was !== draft.count > 1) {   // колонка «Всего» появилась или пропала: перерисовать, вернув курсор в поле
      draw(); const again = main.querySelector('[data-in=typeCount]'); again.focus(); again.value = d; again.setSelectionRange(d.length, d.length); return;
    }
    document.getElementById('xb-grand').innerHTML = grand(draft);
    if (!was) return;
    const head = main.querySelector('[data-role=head]'); if (head) head.textContent = fmt(gettext('Total for %(n)s'), {n:draft.count});
    const shown = offer(fitOf(draft));
    main.querySelectorAll('.li[data-i]').forEach(row => { const r = shown[+row.dataset.i], n = draft.sel[r.k] || 0;
      row.querySelector('[data-role=total]').textContent = rowTotal(r,n); row.querySelector('[data-role=vol]').textContent = rowVol(r,n); });
  },
  typeMod: el => {
    const d = digits(el).slice(0,6), n = +d||0, id = +el.dataset.a; el.value = d ? n : '';
    if (n) modSel.set(id,n); else modSel.delete(id);
    const row = el.closest('.li'); row.classList.toggle('on', !!n); row.querySelector('button').disabled = !n;
    document.getElementById('xb-mtotal').innerHTML = modTotal();
  },
  findMod: el => { modQ = el.value; S.modules.forEach(r => { const row = main.querySelector(`[data-mod="${r.id}"]`); if (row) row.hidden = !modShown(r); });
    main.querySelectorAll('.mods .grp').forEach(g => g.hidden = !grpShown(g.dataset.g)); },
  recFind: el => { recQ = el.value; recFilter(); },
  recStatus: el => { recSt = el.value; recFilter(); },
  search: el => { query = el.value; main.querySelectorAll('.board tbody tr[data-no]').forEach(tr => tr.hidden = !found(S.orders.find(o=>o.no===tr.dataset.no))); },
  due: el => { due = el.value; },
  sup: el => {
    const fid = el.closest('.supply').dataset.fid, row = el.closest('[data-line]'), key = row.dataset.line;
    if (el.dataset.f === 'n') { const d = digits(el); el.value = d ? Math.min(+row.dataset.free, +d) : ''; }
    const forms = typed[fid] = typed[fid] || {};
    (forms[key] = forms[key] || {})[el.dataset.f] = el.value; el.classList.remove('is-invalid');
    if (el.dataset.f !== 'price') return;
    const x = quotes[fid] && quotes[fid][row.dataset.ref];
    row.querySelector('[data-role=diff]').innerHTML = percent(parseNumber(el.value), x ? reference(x) : null);
  },
  taken: el => { const d = digits(el); el.value = d; },
  dirty: () => { saved = false; document.getElementById('xb-saved').textContent = ''; },
};
main.addEventListener('click', e => { const el = e.target.closest('[data-do]'); if (el && !el.disabled && !(el.tagName === 'TR' && e.target.tagName === 'INPUT')) DO[el.dataset.do](el.dataset.a, el.dataset.b, el); });
// суммы разбиваются по разрядам прямо при наборе; 120m и 1.2b разворачиваются, когда уходишь из поля
function spaced(el) {
  if (!/^[\d\s]+$/.test(el.value)) return;
  const before = el.value.slice(0, el.selectionStart).replace(/\D/g,'').length, text = money(+el.value.replace(/\D/g,''));
  if (text === el.value) return;
  let at = 0; for (let seen = 0; at < text.length && seen < before; at++) if (/\d/.test(text[at])) seen++;
  el.value = text; if (document.activeElement === el) el.setSelectionRange(at, at);
}
main.addEventListener('input', e => { const el = e.target.closest('[data-in]'); if (!el) return; if (el.matches('[data-money]')) spaced(el); IN[el.dataset.in](el); });
main.addEventListener('change', e => { const el = e.target; if (el.dataset.in !== 'taken') return;
  const want = Math.min(+el.dataset.max, Math.max(+el.dataset.min, +el.value || 0)), was = +el.getAttribute('value');
  el.value = want; (el.dataset.kind === 'hull' ? hullBy : takeBy)(el.dataset.a, want - was); });
main.addEventListener('focusout', e => { const el = e.target; if (!el.matches('[data-money]')) return;
  const n = parseNumber(el.value); if (n !== null && money(n) !== el.value) { el.value = money(n); el.dispatchEvent(new Event('input', {bubbles:true})); } });
main.addEventListener('focusin', e => { if (e.target.matches('input[type=text]')) e.target.select(); });
main.addEventListener('keydown', e => { if (e.key !== 'Enter' || !e.target.matches('input')) return; e.target.blur(); });
// после ухода из поля показываем то число, которое реально принято
main.addEventListener('focusout', e => { const el = e.target.closest('[data-in]'); if (!el) return;
  if (el.dataset.in === 'typeQty' && draft) el.value = draft.sel[offer(fitOf(draft))[+el.dataset.a].k] || 0;
  if (el.dataset.in === 'typeCount' && draft) el.value = draft.count;
  if (el.dataset.in === 'typeMod') el.value = modSel.get(+el.dataset.a) || 0; });

function current() {
  const h = location.hash.slice(1);
  if ((h==='manage' && S.me.settings) || (h==='board' && S.me.admin) || (h==='fits' && S.me.fits) || (h==='shop' && S.me.order) || h==='orders') return h;
  return S.me.order ? 'shop' : S.me.fits ? 'fits' : (S.me.settings && !S.me.build ? 'manage' : 'orders');
}
function draw() {
  const cur = current();
  // протухший токен нашего маркета: видит только его владелец
  const alert = document.getElementById('xb-token');
  alert.hidden = !S.token_alert;
  if (S.token_alert) alert.innerHTML = `<div class="d-flex flex-wrap align-items-center gap-2"><span class="flex-fill">${fmt(gettext('The %(name)s token is not valid: greyed-out "on the market" rows do not work.'), {name:esc(S.token_alert)})}</span><a class="btn btn-sm btn-primary" href="${root.dataset.token}">${gettext('Refresh token')}</a></div>`;
  document.getElementById('n-shop').hidden = !S.me.order;
  document.getElementById('n-manage').hidden = !S.me.settings;
  document.getElementById('n-fits').hidden = !S.me.fits;
  document.getElementById('n-board').hidden = !S.me.admin;
  for (const t of ['shop','orders','fits','manage','board']) { const a = document.querySelector(`#n-${t} a`); a.classList.toggle('active', t===cur); a.classList.toggle('fw-bold', t===cur); }
  main.innerHTML = {shop, orders:ordersView, fits:fitsView, manage:manageView, board:boardView}[cur]();
  main.querySelectorAll('.supply').forEach(f => loadQuote(f.dataset.fid));
  if (cur === 'manage' && section === 'records' && S.me.admin) recSync();
  if (cur === 'board') main.querySelectorAll('.kb textarea').forEach(kbFit);
}
// при переходе между вкладками берём с сервера свежие заказы и цены
window.addEventListener('hashchange', async () => { for (const k in quotes) delete quotes[k]; saved = false; showError(''); draw(); if (await call('state/')) draw(); });
history.replaceState({xbstep: step}, '');
// кнопка «Назад» браузера возвращает на прошлый шаг заказа, а не из портала
window.addEventListener('popstate', e => {
  if (!e.state || !e.state.xbstep) return;
  step = e.state.xbstep; sent = []; againNote = '';
  if (step === 2 && !draft) step = 1;
  draw();
});
tidy();
if (left) { cart = left.items; left = null; tidy(); if (cart.length) step = 3; }
draw();
})();
