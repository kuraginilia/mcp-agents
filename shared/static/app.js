let kind = '', pending = null;
const $ = id => document.getElementById(id);
async function api(url, data) {
  const res = await fetch(url, data === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
  if (!res.ok) throw new Error(`Ошибка HTTP ${res.status}`);
  return res.json();
}
function render(data) {
  if (data.messages?.length) {
    $('messages').replaceChildren(...data.messages.map(m => {
      const el = document.createElement('div'); el.className = 'bubble ' + m.role;
      const b = document.createElement('b'); b.textContent = m.role === 'user' ? 'Вы' : 'Агент';
      el.append(b, document.createTextNode(m.text)); return el;
    }));
    $('messages').scrollTop = $('messages').scrollHeight;
  }
  if (data.logs?.length) {
    $('count').textContent = `${data.logs.length} событий`;
    $('logs').replaceChildren(...[...data.logs].reverse().map(l => {
      const el = document.createElement('details'), summary = document.createElement('summary');
      summary.className = l.ok ? 'ok' : 'error';
      summary.textContent = `${l.ok ? '✓ Результат получен' : '○ Не выполнено / ошибка'} · ${l.tool}${l.city ? ' · ' + l.city : ''}`;
      const pre = document.createElement('pre'); pre.textContent = JSON.stringify(l, null, 2);
      el.append(summary, pre); return el;
    }));
  }
  pending = data.pending;
  $('confirmation').hidden = !pending;
  if (pending) $('change').textContent = `№${pending.id} · ${pending.client}: «${pending.old}» → «${pending.new}»`;
}
async function table() {
  const data = await api('/api/table'); render(data);
  $('tableerror').textContent = data.error || '';
  $('rows').replaceChildren(...data.rows.map(row => {
    const tr = document.createElement('tr');
    row.forEach(value => {const td = document.createElement('td'); td.textContent = value; tr.append(td);});
    return tr;
  }));
}
async function busy(action) {
  document.querySelectorAll('button').forEach(b => b.disabled = true);
  $('status').textContent = 'Агент работает с инструментами…';
  try {await action(); $('status').textContent = 'Готов к запросу';}
  catch(e) {$('status').textContent = e.message;}
  finally {document.querySelectorAll('button').forEach(b => b.disabled = false);}
}
$('form').onsubmit = e => {e.preventDefault(); const text = $('message').value.trim(); if (!text) return;
  busy(async () => {render(await api('/api/chat', {message:text, broken:$('broken').checked})); $('message').value = ''; if(kind === 'pro') await table();});};
$('refresh').onclick = () => busy(table);
$('confirm').onclick = () => busy(async () => {render(await api('/api/confirm', {token:pending.token})); await table();});
$('cancel').onclick = () => busy(async () => render(await api('/api/cancel', {})));
(async () => {
  try {
    const data = await api('/api/state'); kind = data.kind; render(data);
    $('title').textContent = kind === 'lite' ? 'LITE · Погода через MCP' : 'PRO · Заявки на ремонт';
    $('subtitle').textContent = kind === 'lite' ? 'Удалённый Open-Meteo MCP · свежие данные для каждого города' : 'Локальный Excel MCP · изменения под вашим контролем';
    $('badge').textContent = kind === 'lite' ? 'УДАЛЁННЫЙ MCP' : 'ЛОКАЛЬНЫЙ MCP';
    $('offline').hidden = kind !== 'lite'; $('tablecard').hidden = kind !== 'pro';
    if (kind === 'pro') await busy(table);
  } catch(e) {$('status').textContent = e.message;}
})();
