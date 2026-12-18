'use strict';
const byId = id => document.getElementById(id);
const pad = byId('pad'), knob = byId('knob'), feedback = byId('feedback');
const arm = byId('arm'), reset = byId('reset'), estop = byId('estop');
const client = Array.from(crypto.getRandomValues(new Uint8Array(16)), x =>
  x.toString(16).padStart(2, '0')).join('');
let token = '', seq = 0, pointer = null, holding = false, localArm = false;
let throttle = 0, turn = 0, sampleBusy = false, commandBusy = false, statusBusy = false;
let gate = 0, status = null, lastStatus = 0;
const keys = new Set();
const say = message => { feedback.textContent = message; };
const neutral = () => !holding && throttle === 0 && turn === 0;
function paint() {
  arm.disabled = !token || !status || status.stop_latched || localArm || commandBusy || !neutral();
  reset.disabled = !token || !status || !status.stop_latched || commandBusy;
  pad.setAttribute('aria-disabled', String(!localArm));
  pad.classList.toggle('holding', holding);
  knob.style.transform = `translate(calc(-50% + ${turn * pad.clientWidth * .30}px),calc(-50% - ${throttle * pad.clientHeight * .30}px))`;
}
function center() {
  const heldPointer = pointer;
  pointer = null;
  holding = false;
  keys.clear();
  throttle = turn = 0;
  if (heldPointer !== null && pad.hasPointerCapture(heldPointer)) {
    pad.releasePointerCapture(heldPointer);
  }
  paint();
}
function disarm(message) {
  gate++;
  localArm = false;
  center();
  if (message) say(message);
}
async function send(action, v = 0, w = 0, deadman = false) {
  if (!token) return false;
  const currentToken = token;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 450);
  try {
    const response = await fetch('/api/control', {
      method: 'POST', cache: 'no-store', redirect: 'error', signal: controller.signal,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ action, client, seq: ++seq, throttle: v, turn: w, deadman })
    });
    if (response.status === 401 && token === currentToken) {
      token = '';
      byId('token').value = '';
      disarm('Код отклонён. Введите его заново.');
    }
    return response.ok;
  } catch { return false; }
  finally { clearTimeout(timer); }
}
function release() {
  const hadControl = localArm || holding;
  disarm(hadControl ? 'Стик отпущен. Для движения снова нажмите «Разрешить».' : '');
  if (hadControl) void send('release');
}
async function sample(first = false) {
  if (sampleBusy || !holding || !localArm) return;
  sampleBusy = true;
  const epoch = gate;
  const ok = await send('sample', first ? 0 : throttle, first ? 0 : turn, true);
  sampleBusy = false;
  if (!ok && gate === epoch) {
    disarm('Нет подтверждения команды. Проверьте связь и снова нажмите «Разрешить».');
    void send('release');
  }
}
function move(x, y) {
  const length = Math.max(1, Math.hypot(x, y));
  const deadzone = .07;
  turn = Math.abs(x / length) < deadzone ? 0 : x / length;
  throttle = Math.abs(y / length) < deadzone ? 0 : y / length;
  paint();
}
function readPointer(event) {
  const rect = pad.getBoundingClientRect();
  move((event.clientX - rect.left - rect.width / 2) / (rect.width * .35),
       (rect.top + rect.height / 2 - event.clientY) / (rect.height * .35));
}
pad.addEventListener('pointerdown', e => {
  if (!localArm || holding || e.button !== 0 || sampleBusy) return;
  e.preventDefault();
  pad.focus({ preventScroll: true });
  pointer = e.pointerId;
  try { pad.setPointerCapture(pointer); }
  catch { release(); return; }
  holding = true;
  throttle = turn = 0;
  paint();
  void sample(true);
});
pad.addEventListener('pointermove', e => {
  if (pointer === e.pointerId && holding) readPointer(e);
});
for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) {
  pad.addEventListener(event, e => { if (pointer === e.pointerId) release(); });
}
const arrows = ['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'];
const updateKeys = () => move(Number(keys.has('ArrowRight')) - Number(keys.has('ArrowLeft')),
                               Number(keys.has('ArrowUp')) - Number(keys.has('ArrowDown')));
pad.addEventListener('keydown', e => {
  if (e.code !== 'Space' && !arrows.includes(e.code)) return;
  e.preventDefault();
  if (!localArm || pointer !== null) return;
  if (e.code === 'Space' && !holding && !e.repeat && !sampleBusy) {
    holding = true;
    throttle = turn = 0;
    paint();
    void sample(true);
  } else if (arrows.includes(e.code) && holding) {
    keys.add(e.code);
    updateKeys();
  }
});
pad.addEventListener('keyup', e => {
  if (e.code === 'Space' && holding && pointer === null) {
    e.preventDefault();
    release();
  } else if (arrows.includes(e.code)) {
    keys.delete(e.code);
    if (holding && pointer === null) updateKeys();
  }
});
pad.addEventListener('blur', () => { if (holding) release(); });
window.addEventListener('blur', release);
window.addEventListener('pagehide', release);
document.addEventListener('visibilitychange', () => { if (document.hidden) release(); });

async function refresh() {
  if (statusBusy) return;
  statusBusy = true;
  const statusEpoch = gate, duringCommand = commandBusy;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 600);
  try {
    const response = await fetch('/api/status', { cache: 'no-store', redirect: 'error', signal: controller.signal });
    if (!response.ok) throw Error('status');
    const q = await response.json();
    if (typeof q.armed !== 'boolean' || typeof q.stop_latched !== 'boolean') throw Error('format');
    status = q;
    lastStatus = performance.now();
    if ((q.stop_latched || !q.armed) && localArm && !commandBusy && !duringCommand && gate === statusEpoch) {
      disarm(q.stop_latched ? 'Блокировка СТОП. Снимите её только после проверки.' : 'Разрешение снято контроллером.');
    }
    const mode = String(q.mode || 'не указан'), preview = mode === 'preview';
    byId('mode').textContent = preview ? 'Стенд · предпросмотр' : 'Вывешенный стенд · UART';
    byId('mode-note').textContent = preview
      ? 'Предпросмотр команд. Фактическое движение не подтверждается.'
      : 'Л / П — расчётные команды, не измеренные обороты колёс.';
    byId('nav').textContent = q.nav_ready === true ? 'Готова' : 'Нет оценки';
    byId('wheels').textContent = [q.left, q.right].map(v => Number.isFinite(v) ? String(v) : '—').join(' / ');
    const c = byId('connection');
    c.dataset.tone = q.stop_latched ? 'stop' : localArm ? 'ready' : 'idle';
    c.textContent = q.stop_latched ? 'СТОП зафиксирован' :
      localArm ? 'Разрешено · удерживайте стик' : 'Связь есть · движение не разрешено';
  } catch {
    status = null;
    if (localArm || holding) release();
    const c = byId('connection');
    c.dataset.tone = 'stop';
    c.textContent = 'Связь с ровером потеряна';
    byId('mode').textContent = '—'; byId('nav').textContent = '—'; byId('wheels').textContent = '— / —';
  } finally {
    clearTimeout(timer);
    statusBusy = false;
    paint();
  }
}
byId('token-form').addEventListener('submit', event => {
  event.preventDefault();
  const next = byId('token').value.trim();
  if (localArm || holding) release();
  token = next;
  byId('token').value = '';
  say(token ? 'Код принят в этой вкладке. Нажмите «Разрешить» для его проверки.' : 'Введите код оператора.');
  paint();
  void refresh();
});
arm.addEventListener('click', async () => {
  if (!neutral() || !token || !status || localArm || commandBusy) return;
  commandBusy = true;
  const epoch = ++gate;
  paint();
  const ok = await send('arm');
  if (epoch === gate && ok) {
    localArm = true;
    say('Движение разрешено. Удерживайте стик; отпускание снимает разрешение.');
  } else if (epoch === gate) say('Разрешение не получено. Проверьте код, связь и блокировку СТОП.');
  commandBusy = false;
  paint();
  void refresh();
});
estop.addEventListener('click', async () => {
  disarm('Отправляю СТОП…');
  const ok = await send('estop');
  say(ok ? 'СТОП подтверждён контроллером.' :
    'Нет подтверждения СТОП. При необходимости остановите ровер физически.');
  void refresh();
});
reset.addEventListener('click', async () => {
  if (commandBusy || !token || !status?.stop_latched) return;
  commandBusy = true;
  disarm();
  const ok = await send('reset');
  say(ok ? 'Блокировка снята. Движение не разрешено.' : 'Блокировка не снята.');
  commandBusy = false;
  paint();
  void refresh();
});
setInterval(() => {
  if (holding && performance.now() - lastStatus > 1050) release();
  else void sample();
}, 65);
setInterval(() => { if (!document.hidden) void refresh(); }, 300);
paint();
void refresh();
