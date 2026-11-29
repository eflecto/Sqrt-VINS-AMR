(() => {
  const $ = id => document.getElementById(id);
  const canvas = $('map');
  const ctx = canvas.getContext('2d');
  const TILE = 256;
  const tiles = new Map();
  let center = {lat: 0, lon: 0};
  let zoom = 15;
  let userMovedMap = false;
  let everCentered = false;
  let data = null;
  let drag = null;
  let route = JSON.parse(localStorage.getItem('sirius-route') || '{"A":null,"B":null}');

  function mercator(lat, lon, z) {
    const scale = TILE * 2 ** z;
    const x = (lon + 180) / 360 * scale;
    const rad = Math.max(-85.0511, Math.min(85.0511, lat)) * Math.PI / 180;
    const y = (1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2 * scale;
    return {x, y};
  }
  function unproject(x, y, z) {
    const scale = TILE * 2 ** z;
    return {lon: x / scale * 360 - 180, lat: Math.atan(Math.sinh(Math.PI * (1 - 2 * y / scale))) * 180 / Math.PI};
  }
  function worldToScreen(lat, lon) {
    const c = mercator(center.lat, center.lon, zoom), p = mercator(lat, lon, zoom);
    return {x: canvas.clientWidth / 2 + p.x - c.x, y: canvas.clientHeight / 2 + p.y - c.y};
  }
  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(canvas.clientWidth * dpr);
    canvas.height = Math.round(canvas.clientHeight * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }
  function drawDot(point, color, label) {
    const p = worldToScreen(point.lat, point.lon);
    ctx.beginPath(); ctx.arc(p.x, p.y, 13, 0, Math.PI * 2); ctx.fillStyle = '#fff'; ctx.fill();
    ctx.beginPath(); ctx.arc(p.x, p.y, 9, 0, Math.PI * 2); ctx.fillStyle = color; ctx.fill();
    ctx.font = 'bold 10px Arial'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = '#fff'; ctx.fillText(label, p.x, p.y + .3);
  }
  function draw() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#e9eee7'; ctx.fillRect(0, 0, w, h);
    if (!data?.gps && !route.A && !route.B) {
      ctx.strokeStyle = '#d4e2d8'; ctx.lineWidth = 1;
      for (let x = 0; x < w; x += 32) {ctx.beginPath(); ctx.moveTo(x,0); ctx.lineTo(x,h); ctx.stroke();}
      for (let y = 0; y < h; y += 32) {ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(w,y); ctx.stroke();}
    } else {
      const c = mercator(center.lat, center.lon, zoom);
      const left = c.x - w / 2, top = c.y - h / 2;
      const firstX = Math.floor(left / TILE), lastX = Math.floor((left + w) / TILE);
      const firstY = Math.floor(top / TILE), lastY = Math.floor((top + h) / TILE);
      const count = 2 ** zoom;
      for (let ty = firstY; ty <= lastY; ty++) for (let tx = firstX; tx <= lastX; tx++) {
        const px = tx * TILE - left, py = ty * TILE - top;
        ctx.strokeStyle = '#d5e2d8'; ctx.strokeRect(px, py, TILE, TILE);
        if (ty < 0 || ty >= count) continue;
        const wrappedX = ((tx % count) + count) % count;
        const key = `${zoom}/${wrappedX}/${ty}`;
        let item = tiles.get(key);
        if (!item) {
          const image = new Image(); item = {image, loaded: false}; tiles.set(key, item);
          image.onload = () => {item.loaded = true; draw();};
          image.onerror = () => {item.failed = true;};
          image.src = `https://tile.openstreetmap.org/${key}.png`;
        }
        if (item.loaded) ctx.drawImage(item.image, px, py, TILE, TILE);
      }
    }
    if (tiles.size > 240) {
      const keys = [...tiles.keys()].slice(0, tiles.size - 160);
      keys.forEach(key => tiles.delete(key));
    }
    const track = data?.track || [];
    if (track.length > 1) {
      ctx.beginPath();
      track.forEach(([lat, lon], i) => {const p = worldToScreen(lat, lon); if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);});
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 7; ctx.lineJoin = 'round'; ctx.stroke();
      ctx.strokeStyle = '#15846e'; ctx.lineWidth = 3; ctx.stroke();
    }
    if (route.A) drawDot(route.A, '#168675', 'A');
    if (route.B) drawDot(route.B, '#dd724a', 'B');
    if (data?.gps) {
      const p = worldToScreen(data.gps.lat, data.gps.lon);
      ctx.beginPath(); ctx.arc(p.x, p.y, 19, 0, Math.PI * 2); ctx.fillStyle = '#16867544'; ctx.fill();
      ctx.beginPath(); ctx.arc(p.x, p.y, 11, 0, Math.PI * 2); ctx.fillStyle = '#fff'; ctx.fill();
      ctx.beginPath(); ctx.arc(p.x, p.y, 7, 0, Math.PI * 2); ctx.fillStyle = '#168675'; ctx.fill();
    }
  }
  function updateWaypointUI() {
    for (const name of ['A', 'B']) $('point' + name).textContent = route[name] ? `${route[name].lat.toFixed(6)}, ${route[name].lon.toFixed(6)}` : 'Не задан';
    $('exportMission').disabled = !(route.A && route.B);
    localStorage.setItem('sirius-route', JSON.stringify(route)); draw();
  }
  $('setA').onclick = () => {
    if (!data?.gps) {alert('Сначала нужен действующий GNSS-фикс робота.'); return;}
    route.A = {lat: data.gps.lat, lon: data.gps.lon}; updateWaypointUI();
  };
  $('setB').onclick = () => {if (!everCentered) {alert('Сначала дождитесь координат робота, затем переместите карту к точке назначения.'); return;} route.B = {...center}; updateWaypointUI();};
  $('exportMission').onclick = () => {
    const blob = new Blob([JSON.stringify({format: 'sirius-route-draft-v1', created_at: new Date().toISOString(), start: route.A, goal: route.B, note: 'Локальный черновик. Роботу не отправлен.'}, null, 2)], {type: 'application/json'});
    const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = 'sirius-route.json'; link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  $('clearMission').onclick = () => {route = {A:null, B:null}; updateWaypointUI();};
  $('clearRoutePanel').onclick = $('clearMission').onclick;
  function showPanel(view) {
    const panel = $('sidePanel');
    $('routeView').hidden = view !== 'route';
    $('diagView').hidden = view !== 'diag';
    $('panelTitle').textContent = view === 'route' ? 'Маршрут' : 'Диагностика';
    panel.classList.add('open');
  }
  $('openRoute').onclick = () => showPanel('route');
  $('openDiag').onclick = () => showPanel('diag');
  $('closePanel').onclick = () => $('sidePanel').classList.remove('open');
  $('copyCoords').onclick = async () => {
    if (!data?.gps) return;
    const coordinates = `${data.gps.lat.toFixed(7)}, ${data.gps.lon.toFixed(7)}`;
    try {
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(coordinates);
      else {
        const field = document.createElement('textarea');
        field.value = coordinates;
        field.style.position = 'fixed'; field.style.opacity = '0';
        document.body.appendChild(field); field.select();
        if (!document.execCommand('copy')) throw Error('copy unavailable');
        field.remove();
      }
      $('copyCoords').textContent = '✓';
      setTimeout(() => $('copyCoords').textContent = '⧉', 1500);
    } catch (_) {window.prompt('Координаты робота', coordinates);}
  };
  $('zoomIn').onclick = () => {zoom = Math.min(19, zoom + 1); draw();};
  $('zoomOut').onclick = () => {zoom = Math.max(3, zoom - 1); draw();};
  $('centerRobot').onclick = () => {if (data?.gps) {center = {lat: data.gps.lat, lon: data.gps.lon}; userMovedMap = false; draw();}};
  canvas.addEventListener('pointerdown', e => {drag = {x: e.clientX, y: e.clientY, center: mercator(center.lat, center.lon, zoom)}; canvas.setPointerCapture(e.pointerId);});
  canvas.addEventListener('pointermove', e => {if (!drag) return; center = unproject(drag.center.x + drag.x - e.clientX, drag.center.y + drag.y - e.clientY, zoom); userMovedMap = true; draw();});
  canvas.addEventListener('pointerup', () => {drag = null;});
  canvas.addEventListener('pointercancel', () => {drag = null;});
  canvas.addEventListener('wheel', e => {e.preventDefault(); zoom = Math.min(19, Math.max(3, zoom + (e.deltaY < 0 ? 1 : -1))); draw();}, {passive:false});

  function display(v, digits = 0) {return v == null || !Number.isFinite(v) ? '—' : v.toFixed(digits);}
  function render(d) {
    data = d;
    const connected = d.connected;
    const localTest = d.sender === '127.0.0.1' || d.mode === 'LAN TEST';
    document.querySelector('.signal-card').classList.toggle('connected', connected);
    document.querySelector('.status-bar').classList.toggle('connected', connected);
    $('connection').textContent = connected ? (localTest ? 'Локальный тест' : 'Телеметрия идёт') : 'Ожидание данных';
    $('mode').textContent = d.mode || (connected ? 'Режим неизвестен' : 'Нет данных');
    $('stateText').textContent = connected ? (localTest ? 'Данные поступают с этого компьютера. Радиоканал не проверен.' : (d.mode ? 'Состояние получено от робота по радиоканалу ELRS.' : 'Пакеты идут, но статус робот пока не передал.')) : 'Ждём пакеты от GX12. Двигательное управление находится на роботе и пульте.';
    $('packetAge').textContent = d.packet_age_s == null ? '—' : `${d.packet_age_s.toFixed(1)} с назад`;
    $('footerStatus').textContent = connected ? (localTest ? 'Локальный тест' : 'Канал активен') : 'Ожидание телеметрии';
    const g = d.gps;
    $('lat').textContent = g ? g.lat.toFixed(7) + '°' : '—';
    $('lon').textContent = g ? g.lon.toFixed(7) + '°' : '—';
    $('heading').textContent = g ? Math.round(g.heading_deg) + '°' : '—';
    $('speed').textContent = g ? display(g.speed_mps * 3.6, 1) : '—';
    $('satellites').textContent = g ? String(g.satellites) : '—';
    $('altitude').textContent = g ? display(g.altitude_m) : '—';
    $('mapStatus').textContent = g ? `GNSS · ${d.gps_age_s.toFixed(1)} с назад` : 'GNSS ожидается';
    $('mapPlaceholder').classList.toggle('hidden', !!g);
    if (g && !everCentered) {center = {lat:g.lat, lon:g.lon}; everCentered = true;}
    if (g && !userMovedMap) {center = {lat:g.lat, lon:g.lon};}
    $('link').textContent = d.link ? String(d.link.uplink_lq) : '—';
    $('linkDetail').textContent = d.link ? `${d.link.uplink_rssi_dbm} dBm` : '—';
    $('source').textContent = d.sender || '—';
    $('packets').textContent = d.packets.toLocaleString('ru-RU');
    $('invalid').textContent = d.invalid.toLocaleString('ru-RU');
    $('voltage').textContent = d.battery ? display(d.battery.voltage_v, 1) + ' В' : '—';
    draw();
  }
  async function poll() {
    try {const response = await fetch('/api/telemetry', {cache:'no-store'}); if (!response.ok) throw Error(); render(await response.json());}
    catch (_) {$('connection').textContent='Нет связи с НСУ'; document.querySelector('.signal-card').classList.remove('connected'); document.querySelector('.status-bar').classList.remove('connected');}
  }
  function tickClock() {$('clock').textContent = new Date().toLocaleTimeString('ru-RU', {hour:'2-digit', minute:'2-digit'});}
  window.addEventListener('resize', resize);
  updateWaypointUI(); resize(); tickClock(); poll(); setInterval(poll, 1000); setInterval(tickClock, 1000);
})();
