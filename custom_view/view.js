// Process view of the lab automation cell (custom_view/__init__.py explains the data).
//
// What moves on screen is measured, not guessed: xBot poses (xbots, 20 Hz) are
// played back PLAYBACK_DELAY_S behind the hub clock and interpolated between
// samples, so the deck is smooth and matches the hardware within that delay.
// Robot cards take their state from telemetry_<id> (a robot whose joints move
// is MOVING) and from what the cycle publishes (programs sent, robot idle),
// which also feeds the activity list; the app's live events give the step and
// the metrics.
// No library and nothing from a CDN, on purpose (show-floor networks).
(function () {
    'use strict';

    const POLL_MS = 100;
    // Behind the hub clock by this much, a sample on each side of the
    // displayed time has (almost always) arrived: 20 Hz sampling + 100 ms poll.
    const PLAYBACK_DELAY_S = 0.35;
    const KEEP_S = 6;
    const FALLBACK_STATUS_MS = 500;    // only while the live event stream is down
    const FALLBACK_METRICS_MS = 2000;
    const PHASES_REFRESH_MS = 15000;
    const FEED_SIZE = 8;
    // Programs sent but never confirmed by a wait (the changer's, typically):
    // a robot that stayed still this long has run them (longer than the 1 s
    // gripper delays in the programs).
    const STILL_S = 3;
    const TRAIL_S = 0.8;
    const TRAIL_SEGMENTS = 14;
    const STALE_S = 2;
    const XBOT_FAULT_STATES = ['XBOT_OBSTACLE_DETECTED', 'XBOT_HOLDPOSITION', 'XBOT_STOPPED', 'XBOT_ERROR'];
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const DEG = Math.PI / 180;
    const RING_LENGTH = 2 * Math.PI * 100;

    const $ = id => document.getElementById(id);

    // --- Helpers --------------------------------------------------------------

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function svgEl(tag, attrs, parent) {
        const node = document.createElementNS(SVG_NS, tag);
        Object.entries(attrs || {}).forEach(([k, v]) => node.setAttribute(k, v));
        if (parent) parent.appendChild(node);
        return node;
    }

    function setAttr(node, name, value) {
        const v = String(value);
        if (node.getAttribute(name) !== v) node.setAttribute(name, v);
    }

    function setText(node, text) {
        if (node.textContent !== text) node.textContent = text;
    }

    function setClass(node, className) {
        if (node.getAttribute('class') !== className) node.setAttribute('class', className);
    }

    function fmtDuration(value) {
        const s = Number(value);
        if (value === null || value === undefined || !Number.isFinite(s)) return '—';
        if (s < 60) return `${s.toFixed(1)} s`;
        const h = Math.floor(s / 3600);
        const m = Math.floor((s % 3600) / 60);
        const sec = String(Math.floor(s % 60)).padStart(2, '0');
        return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`;
    }

    function fmtAgo(seconds) {
        if (!Number.isFinite(seconds) || seconds < 1) return 'now';
        if (seconds < 60) return `${Math.floor(seconds)} s ago`;
        return `${Math.floor(seconds / 60)} min ago`;
    }

    const fmtClock = date => date.toLocaleTimeString([], { hour12: false });

    // "nest_one_random ×25 → Move to zero joints"
    function summarize(tasks) {
        const out = [];
        tasks.forEach(name => {
            const last = out[out.length - 1];
            if (last && last.name === name) last.n += 1;
            else out.push({ name, n: 1 });
        });
        return out.map(o => (o.n > 1 ? `${o.name} ×${o.n}` : o.name)).join(' → ');
    }

    const lerp = (a, b, f) => a + (b - a) * f;

    function angleLerp(a, b, f) {   // shortest way round
        const d = ((((b - a) + Math.PI) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
        return a + d * f;
    }

    // --- Hub clock --------------------------------------------------------------
    // offset = hub time - page time. Each reply gives an estimate that is late
    // by its network delay, so the largest estimate is the best one. A much
    // smaller one means the hub restarted.

    const perfS = () => performance.now() / 1000;
    let clockOffset = null;

    function observeHubTime(now) {
        const estimate = now - perfS();
        if (clockOffset === null || estimate > clockOffset || estimate < clockOffset - 1) clockOffset = estimate;
    }

    const hubNow = () => (clockOffset === null ? null : perfS() + clockOffset);
    const wallOf = t => {
        const now = hubNow();
        return now === null ? new Date() : new Date(Date.now() - (now - t) * 1000);
    };

    // --- Sampled channels ----------------------------------------------------------

    let series = {};   // channel -> [[t, value], ...], oldest first

    function pushSample(ch, t, v) {
        const s = series[ch] || (series[ch] = []);
        if (s.length && t < s[s.length - 1][0]) return;
        s.push([t, v]);
    }

    function trimSeries(now) {
        Object.values(series).forEach(s => {
            let drop = 0;
            while (drop < s.length - 2 && s[drop + 1][0] < now - KEEP_S) drop++;
            if (drop) s.splice(0, drop);
        });
    }

    // The samples around time T: {a, b, f} to interpolate, b null past the newest.
    function bracket(ch, T) {
        const s = series[ch];
        if (!s || !s.length) return null;
        for (let i = s.length - 1; i >= 0; i--) {
            if (s[i][0] <= T) {
                const next = s[i + 1];
                return next ? { a: s[i][1], b: next[1], f: (T - s[i][0]) / (next[0] - s[i][0]) }
                            : { a: s[i][1], b: null, f: 0 };
            }
        }
        return { a: s[0][1], b: null, f: 0 };
    }

    function jointsAt(id, T) {
        const br = bracket(`telemetry_${id}`, T);
        const ja = br && br.a && br.a.joints_deg;
        if (!Array.isArray(ja)) return null;
        const jb = br.b && br.b.joints_deg;
        return Array.isArray(jb) ? ja.map((v, i) => lerp(v, jb[i], br.f)) : ja.slice();
    }

    function xbotsAt(T) {
        const br = bracket('xbots', T);
        if (!br || !br.a) return null;
        const out = {};
        Object.entries(br.a).forEach(([id, pa]) => {
            const pb = br.b && br.b[id];
            out[id] = pb
                ? { x: lerp(pa[0], pb[0], br.f), y: lerp(pa[1], pb[1], br.f),
                    rz: angleLerp(pa[2], pb[2], br.f), state: (br.f < 0.5 ? pa : pb)[3] }
                : { x: pa[0], y: pa[1], rz: pa[2], state: pa[3] };
        });
        return out;
    }

    function newestSampleT() {
        let newest = null;
        Object.values(series).forEach(s => {
            if (s.length && (newest === null || s[s.length - 1][0] > newest)) newest = s[s.length - 1][0];
        });
        return newest;
    }

    // --- State ------------------------------------------------------------------------

    let layout = null;
    let stations = {};    // robot id -> {meta, root, refs, groups, lastSent, lastMovingAt}
    let pucks = {};       // xBot id -> {refs, trail}
    let spinEnd = {};     // xBot id -> hub time its commanded spin ends
    let feed = [];        // newest first: {id, wall, who, what, level}
    let feedVersion = 0;
    let feedSeq = 0;
    let feedShownUpTo = null;   // newest id already on screen: only newer entries animate in
    let cycle = { start: null, number: null, open: false };
    let status = null;
    let statusAt = 0;
    let prod = null;
    let prodAt = 0;
    let phaseInfo = { declared: [], avg: {} };
    let lastActivePhase = -1;
    let hubErrors = 0;

    function addFeed(wall, who, what, level) {
        feedSeq += 1;
        feed.unshift({ id: feedSeq, wall, who, what, level: level || '' });
        if (feed.length > FEED_SIZE) feed.length = FEED_SIZE;
        feedVersion += 1;
    }

    const robotLabel = id => (stations[id] ? stations[id].meta.label : id);
    const deckY = y => (layout.flyway - y) * 1000;   // planar +Y up on screen

    // --- Building the scene (once per layout) ----------------------------------------

    function setLayout(next) {
        const same = layout && JSON.stringify(layout) === JSON.stringify(next);
        layout = next;
        if (same) return;
        buildStations();
        buildDeck();
    }

    function buildStations() {
        const box = $('stations');
        box.replaceChildren();
        const previous = stations;
        stations = {};
        layout.robots.forEach(meta => {
            const root = el('div', 'station');
            const head = el('div', 'station-head');
            const titles = el('div');
            titles.append(el('div', 'station-name', meta.label), el('div', 'station-role', meta.role));
            const pill = el('span', 'pill', '—');
            head.append(titles, pill);
            const last = el('div', 'station-last', '');
            const info = el('div', 'station-meta', '');
            root.append(head, last, info);
            box.appendChild(root);

            const old = previous[meta.id];
            stations[meta.id] = {
                meta, root,
                refs: { pill, last, info },
                groups: old ? old.groups : [],
                lastSent: old ? old.lastSent : null,
                lastMovingAt: 0,
            };
        });
    }

    function buildDeck() {
        const deck = $('deck');
        deck.replaceChildren();
        const tile = layout.flyway * 1000;
        const width = layout.lanes.length * tile;
        deck.setAttribute('viewBox', `-24 -24 ${width + 48} ${tile + 96}`);

        layout.lanes.forEach((lane, i) => {
            const box = { x: i * tile + 4, y: 4, width: tile - 8, height: tile - 8, rx: 12 };
            svgEl('rect', Object.assign({ class: 'tile' }, box), deck);
            svgEl('rect', Object.assign({ class: 'tile-grid' }, box), deck);
        });
        [1, -1].forEach(side => {
            const Y = deckY(layout.lane_y + side * layout.swap_offset);
            svgEl('line', { class: 'corridor', x1: 16, y1: Y, x2: width - 16, y2: Y }, deck);
        });
        layout.lanes.forEach(lane => {
            const X = lane.x * 1000;
            const Y = deckY(layout.lane_y);
            svgEl('line', { class: 'lane-mark', x1: X - 18, y1: Y, x2: X + 18, y2: Y }, deck);
            svgEl('line', { class: 'lane-mark', x1: X, y1: Y - 18, x2: X, y2: Y + 18 }, deck);
            svgEl('text', { class: 'lane-num', x: X, y: tile + 52 }, deck).textContent = `LANE ${lane.lane}`;
        });

        const trails = svgEl('g', {}, deck);
        const layer = svgEl('g', {}, deck);
        pucks = {};
        layout.xbots.forEach(id => {
            const trailLines = Array.from({ length: TRAIL_SEGMENTS },
                () => svgEl('line', { class: 'trail', 'stroke-opacity': 0 }, trails));
            const g = svgEl('g', { class: 'puck' }, layer);
            const shadow = svgEl('g', { filter: 'url(#fx-shadow)' }, g);
            const shape = svgEl('g', { class: 'puck-shape' }, shadow);
            const rot = svgEl('g', {}, shape);
            svgEl('rect', { class: 'puck-body', x: -58, y: -58, width: 116, height: 116, rx: 16 }, rot);
            svgEl('rect', { class: 'puck-carrier', x: -36, y: -36, width: 72, height: 72, rx: 9 }, rot);
            svgEl('path', { class: 'puck-notch', d: 'M -11 -53 L 11 -53 L 0 -40 Z' }, rot);
            svgEl('circle', { class: 'spin-ring', r: 86 }, g);
            svgEl('text', { class: 'puck-id', x: 0, y: 2 }, g).textContent = String(id);
            const chip = svgEl('text', { class: 'spin-chip', y: -100 }, g);
            pucks[id] = { g, rot, chip, trailLines, trail: [] };
        });
    }

    // --- Rendering ------------------------------------------------------------------------

    function robotState(st, tm, moving, T) {
        if (!tm) return ['', 'NO DATA'];
        if (tm.link === 'disconnected') return ['offline', 'OFFLINE'];
        if (tm.error) return ['error', 'ERROR'];
        if (tm.link === 'monitoring') return ['released', 'RELEASED'];
        if (tm.paused) return ['paused', 'PAUSED'];
        if (moving) return ['moving', 'MOVING'];
        const pending = st.groups.filter(g => !g.done);
        if (pending.length) {
            const lastActivity = Math.max(st.lastMovingAt || 0, pending[pending.length - 1].t);
            if (!Array.isArray(tm.joints_deg) || T - lastActivity <= STILL_S) return ['busy', 'PROGRAMS SENT'];
        }
        return ['', 'IDLE'];
    }

    function renderStations(T, now) {
        Object.values(stations).forEach(st => {
            const id = st.meta.id;
            const br = bracket(`telemetry_${id}`, T);
            const tm = br ? br.a : null;
            const joints = jointsAt(id, T);
            const before = joints && jointsAt(id, T - 0.25);
            const moving = !!(before && Math.max(...joints.map((v, i) => Math.abs(v - before[i]))) > 0.15);
            if (moving) st.lastMovingAt = T;

            const [cls, text] = robotState(st, tm, moving, T);
            const edge = cls === 'moving' ? ' moving' : cls === 'busy' ? ' busy'
                : (cls === 'error' || cls === 'offline') ? ' alert' : '';
            setClass(st.root, `station${edge}`);
            setClass(st.refs.pill, `pill ${cls}`);
            setText(st.refs.pill, text);

            const gripper = tm && tm.gripper;
            const hasGripper = gripper === 'open' || gripper === 'closed' || gripper === 'holding part';
            setText(st.refs.info, !tm ? 'No live data from this robot'
                : hasGripper ? `Gripper ${gripper}` : '');

            const last = st.refs.last;
            if (st.lastSent) {
                const key = `${st.lastSent.text}|${fmtAgo(now - st.lastSent.t)}`;
                if (last.dataset.key !== key) {
                    last.dataset.key = key;
                    last.replaceChildren(st.lastSent.text, el('span', '', ` · ${fmtAgo(now - st.lastSent.t)}`));
                    last.title = st.lastSent.text;
                }
            } else {
                last.dataset.key = '';
                setText(last, 'Nothing sent yet');
            }
        });
    }

    function renderDeck(T) {
        const poses = xbotsAt(T);
        const earlier = xbotsAt(T - 0.15);
        Object.entries(pucks).forEach(([id, pk]) => {
            const home = layout.home[id];
            const pose = (poses && poses[id]) || { x: home[0], y: home[1], rz: 0, state: null };
            const prev = earlier && earlier[id];
            const X = pose.x * 1000;
            const Y = deckY(pose.y);
            setAttr(pk.g, 'transform', `translate(${X.toFixed(1)} ${Y.toFixed(1)})`);
            setAttr(pk.rot, 'transform', `rotate(${(-pose.rz / DEG).toFixed(1)})`);

            const speed = prev ? Math.hypot(pose.x - prev.x, pose.y - prev.y) / 0.15 : 0;
            const turn = prev ? Math.abs(angleLerp(prev.rz, pose.rz, 1) - prev.rz) / 0.15 : 0;
            const spinLeft = (spinEnd[id] || 0) - T;
            const spinning = spinLeft > 0 || turn > 1.5;
            const moving = speed > 0.01 || spinning || pose.state === 'XBOT_MOTION';
            const fault = XBOT_FAULT_STATES.includes(pose.state);
            setClass(pk.g, `puck${moving ? ' moving' : ''}${spinning ? ' spinning' : ''}${fault ? ' fault' : ''}`);
            setText(pk.chip, spinLeft > 0 ? `${Math.ceil(spinLeft)} s` : '');

            // Trail: where the xBot was over the last TRAIL_S, fading out.
            const trail = pk.trail;
            const lastPoint = trail[trail.length - 1];
            if (!lastPoint || Math.hypot(X - lastPoint[1], Y - lastPoint[2]) > 1) trail.push([T, X, Y]);
            while (trail.length && trail[0][0] < T - TRAIL_S) trail.shift();
            const points = trail.length > TRAIL_SEGMENTS + 1
                ? Array.from({ length: TRAIL_SEGMENTS + 1 }, (_, i) => trail[Math.round(i * (trail.length - 1) / TRAIL_SEGMENTS)])
                : trail;
            pk.trailLines.forEach((line, i) => {
                const a = points[i];
                const b = points[i + 1];
                if (!a || !b) {
                    setAttr(line, 'stroke-opacity', 0);
                    return;
                }
                const k = (i + 1) / Math.max(1, points.length - 1);
                setAttr(line, 'x1', a[1].toFixed(1));
                setAttr(line, 'y1', a[2].toFixed(1));
                setAttr(line, 'x2', b[1].toFixed(1));
                setAttr(line, 'y2', b[2].toFixed(1));
                setAttr(line, 'stroke-width', (6 + 22 * k).toFixed(1));
                setAttr(line, 'stroke-opacity', (0.28 * k).toFixed(2));
            });
        });
    }

    function setKpi(id, value, unit) {
        const node = $(id);
        const key = `${value}|${unit || ''}`;
        if (node.dataset.key === key) return;
        node.dataset.key = key;
        node.replaceChildren(value);
        if (unit) node.appendChild(el('small', '', unit));
    }

    function renderCycle(now) {
        const m = (prod && prod.metrics) || {};
        const running = !!m.running;
        const avg = Number(m.average_cycle_duration_s) || null;
        const open = cycle.open && running && now !== null;
        const elapsed = open ? Math.max(0, now - cycle.start) : null;

        const fill = $('ring-fill');
        // Slower than average, beyond normal jitter.
        const over = elapsed !== null && avg !== null && elapsed > avg * 1.02 + 0.3;
        const progress = elapsed === null ? 0 : avg ? Math.min(1, elapsed / avg) : (elapsed % 10) / 10;
        setAttr(fill, 'stroke-dasharray', `${(progress * RING_LENGTH).toFixed(1)} ${RING_LENGTH.toFixed(1)}`);
        setClass(fill, `ring-fill${over ? ' over' : ''}`);

        if (open) {
            setText($('ring-label'), 'Cycle');
            setText($('ring-number'), String(cycle.number ?? '—'));
            setText($('ring-sub'), over ? `+${fmtDuration(elapsed - avg)} over avg` : fmtDuration(elapsed));
        } else {
            setText($('ring-label'), running ? 'Production' : 'Cycles done');
            setText($('ring-number'), m.completed_cycles !== undefined ? String(m.completed_cycles) : '—');
            setText($('ring-sub'), running ? 'Homing…' : 'Not running');
        }
        setClass($('ring-sub'), `ring-sub num${over ? ' over' : ''}`);

        setKpi('kpi-rate', avg ? String(Math.round(3600 / avg)) : '—', avg ? '/h' : '');
        setKpi('kpi-avg', fmtDuration(avg));
        setKpi('kpi-last', fmtDuration(m.last_cycle_duration_s));
        const run = m.elapsed_production_s;
        const runNow = run === null || run === undefined ? null : run + (running ? perfS() - prodAt : 0);
        setKpi('kpi-run', fmtDuration(runNow));
    }

    function phaseAverages() {
        const avg = Object.assign({}, phaseInfo.avg);
        ((prod && prod.steps && prod.steps.stats) || []).forEach(s => {
            if (s.depth === 0 && s.avg_s !== null && s.avg_s !== undefined) avg[s.name] = s.avg_s;
        });
        return avg;
    }

    function renderTimeline() {
        const declared = phaseInfo.declared;
        const box = $('segments');
        if (box.dataset.names !== declared.join('|')) {
            box.dataset.names = declared.join('|');
            box.replaceChildren();
            declared.forEach((name, i) => {
                const seg = el('div', 'segment');
                const bar = el('div', 'seg-bar');
                bar.appendChild(el('div', 'seg-fill'));
                const label = el('div', 'seg-label');
                label.append(el('b', '', String(i + 1).padStart(2, '0')), el('span', '', name));
                label.title = name;
                seg.append(bar, label);
                box.appendChild(seg);
            });
        }

        const avg = phaseAverages();
        const weights = declared.map(n => avg[n] || 0);
        const total = weights.reduce((a, b) => a + b, 0);
        const step = status && status.step;
        const dt = step ? perfS() - statusAt : 0;
        const path = step ? (Array.isArray(step.path) && step.path.length ? step.path : [step.name]) : [];
        const active = path.length ? declared.indexOf(path[0]) : -1;
        if (active >= 0) lastActivePhase = active;
        const faulted = status && String(status.status).toUpperCase() === 'FAULTED';

        Array.from(box.children).forEach((seg, i) => {
            // Width by average duration; short phases keep a readable minimum.
            const share = total > 0 ? Math.max(0.1, weights[i] / total) : 1;
            const flex = `${share.toFixed(3)} 1 0`;
            if (seg.style.flex !== flex) seg.style.flex = flex;
            const failed = faulted && active < 0 && i === lastActivePhase;
            setClass(seg, `segment${i === active ? ' active' : ''}${active >= 0 && i < active ? ' done' : ''}${failed ? ' failed' : ''}`);
            let width = 0;
            if (active >= 0 && i < active) width = 1;
            else if (i === active) {
                const mean = avg[declared[i]];
                width = mean ? Math.min(1, ((step.root_elapsed_s || 0) + dt) / mean) : 0.5;
            } else if (failed) width = 1;
            const pct = `${(width * 100).toFixed(1)}%`;
            const fill = seg.firstChild.firstChild;
            if (fill.style.width !== pct) fill.style.width = pct;
        });

        const now = $('timeline-now');
        const key = step ? `${path.join(' › ')}|${fmtDuration((step.elapsed_s || 0) + dt)}` : 'idle';
        if (now.dataset.key !== key) {
            now.dataset.key = key;
            now.replaceChildren();
            if (step) now.append(el('strong', '', path.join(' › ')), ` · ${fmtDuration((step.elapsed_s || 0) + dt)}`);
            else now.textContent = 'Not running. Start PROD from the Production tab.';
        }
    }

    function renderFeed() {
        const list = $('feed');
        if (list.dataset.version === String(feedVersion)) return;
        list.dataset.version = String(feedVersion);
        list.replaceChildren();
        if (!feed.length) {
            list.appendChild(el('li', 'empty', 'Nothing yet.'));
            return;
        }
        const fresh = feedShownUpTo;
        feedShownUpTo = feed[0].id;
        feed.forEach(item => {
            const li = el('li', `${item.level}${fresh !== null && item.id > fresh ? ' fresh' : ''}`);
            li.append(el('span', 't num', fmtClock(item.wall)), el('span', 'who', item.who.toUpperCase()),
                      el('span', 'what', item.what));
            li.title = item.what;
            list.appendChild(li);
        });
    }

    function renderChrome(now) {
        const overlay = $('overlay');
        let message = '';
        if (hubErrors >= 5) message = 'Reconnecting to the controller…';
        else if (!layout) message = 'Waiting for INITIALIZE: the cell appears once the controller has set it up.';
        overlay.hidden = !message;
        setText(overlay, message);

        const pill = $('live-pill');
        const newest = newestSampleT();
        const fresh = now !== null && newest !== null && now - newest < STALE_S;
        setClass(pill, `live-pill${fresh ? '' : ' stale'}`);
        const label = fresh ? 'LIVE' : 'NO LIVE DATA';
        if (pill.lastChild.textContent !== label) pill.lastChild.textContent = label;
    }

    function render() {
        const now = hubNow();
        if (layout && now !== null) {
            const T = now - PLAYBACK_DELAY_S;
            renderStations(T, now);
            renderDeck(T);
        }
        renderCycle(now);
        renderTimeline();
        renderFeed();
        renderChrome(now);
    }

    function frame() {
        render();
        requestAnimationFrame(frame);
    }

    // --- Hub polling ----------------------------------------------------------------------

    const SAMPLED = ch => ch === 'xbots' || ch.startsWith('telemetry_');
    const PRIORITY = { layout: 0, events: 1 };

    function onEvent(ch, t, v) {
        if (ch === 'layout') { setLayout(v); return; }
        if (ch === 'events') {
            if (v.name === 'cycle_start') cycle = { start: t, number: v.data && v.data.cycle, open: true };
            else if (v.name === 'cycle_end' || v.name === 'cycle_error') cycle.open = false;
            if (v.name === 'cycle_error') addFeed(wallOf(t), 'Cycle', (v.data && v.data.error) || 'Cycle failed', 'error');
            return;
        }
        if (!layout) return;
        if (ch === 'robot_tasks') {
            const st = stations[v.robot];
            const text = summarize(v.tasks || []);
            if (st) {
                st.groups.push({ t, done: false });
                if (st.groups.length > 30) st.groups.splice(0, st.groups.length - 30);
                st.lastSent = { t, text };
            }
            addFeed(wallOf(t), robotLabel(v.robot), text);
        } else if (ch === 'robot_idle') {
            const st = stations[v];
            if (st) st.groups.forEach(g => { if (g.t <= t) g.done = true; });
            addFeed(wallOf(t), robotLabel(v), 'Idle, queued programs done');
        } else if (ch === 'xbot_moves') {
            const what = v.line_up
                ? 'Line up on lanes 1–4'
                : 'Swap · ' + (v.lanes || []).map(([bot, from, to]) => `xBot ${bot}: ${from} → ${to}`).join(' · ');
            addFeed(wallOf(t), 'xBots', what);
        } else if (ch === 'xbot_spin') {
            (v.xbots || []).forEach(id => { spinEnd[id] = t + Number(v.duration_s || 0); });
            addFeed(wallOf(t), 'xBots', `Spin xBot ${(v.xbots || []).join(', ')} · ${fmtDuration(v.duration_s)}`);
        }
    }

    let cursor = null;

    function channels() {
        const base = ['layout', 'events', 'robot_tasks', 'robot_idle', 'xbot_moves', 'xbot_spin', 'xbots'];
        const ids = layout ? layout.robots.map(r => r.id) : ['dispenser', 'nester', 'changer'];
        return base.concat(ids.map(id => `telemetry_${id}`));
    }

    function resetAll() {
        cursor = null;
        clockOffset = null;
        series = {};
        feed = [];
        feedVersion += 1;
        spinEnd = {};
        cycle = { start: null, number: null, open: false };
        Object.values(stations).forEach(st => { st.groups = []; st.lastSent = null; });
        Object.values(pucks).forEach(pk => { pk.trail = []; });
    }

    function ingest(payload) {
        if (payload.now === null || payload.now === undefined) return;
        // A cursor going backwards: the app restarted or switched workspace.
        if (cursor !== null && payload.cursor !== null && payload.cursor < cursor) resetAll();
        cursor = payload.cursor;
        observeHubTime(payload.now);

        const events = [];
        Object.entries(payload.data || {}).forEach(([ch, list]) => {
            list.forEach(([t, v]) => {
                if (SAMPLED(ch)) pushSample(ch, t, v);
                else events.push({ ch, t, v });
            });
        });
        events.sort((a, b) => a.t - b.t || (PRIORITY[a.ch] ?? 9) - (PRIORITY[b.ch] ?? 9));
        events.forEach(e => onEvent(e.ch, e.t, e.v));
        trimSeries(payload.now);
    }

    function pollHub() {
        const params = new URLSearchParams();
        channels().forEach(ch => params.append('ch', ch));
        if (cursor !== null) params.set('after', cursor);
        fetch('/api/data/read?' + params.toString(), { cache: 'no-store' })
            .then(r => {
                if (!r.ok) throw new Error('HTTP ' + r.status);
                return r.json();
            })
            .then(payload => { hubErrors = 0; ingest(payload); })
            .catch(() => { hubErrors += 1; })
            .finally(() => setTimeout(pollHub, POLL_MS));
    }

    // --- Live events (status, metrics), with polling as a fallback ------------------------

    function refreshPhases() {
        fetch('/api/prod/timelines', { cache: 'no-store' })
            .then(r => r.json())
            .then(data => { phaseInfo = { declared: data.declared || [], avg: data.avg_s || {} }; })
            .catch(() => {});
    }

    function onStatus(data) {
        status = data;
        statusAt = perfS();
    }

    function onProd(data) {
        const before = prod && prod.metrics ? prod.metrics.completed_cycles : null;
        prod = data;
        prodAt = perfS();
        if (data.metrics && data.metrics.completed_cycles !== before) refreshPhases();
    }

    const liveUp = () => typeof Live !== 'undefined' && Live.active;

    function fallbackStatus() {
        if (liveUp()) return;
        fetch('/api/status', { cache: 'no-store' }).then(r => r.json()).then(onStatus).catch(() => {});
    }

    function fallbackMetrics() {
        if (liveUp()) return;
        fetch('/api/prod/metrics', { cache: 'no-store' }).then(r => r.json()).then(onProd).catch(() => {});
    }

    // --- Start ------------------------------------------------------------------------------

    if (typeof Live !== 'undefined') {
        Live.on('status', onStatus);
        Live.on('prod', onProd);
        Live.on('notice', n => {
            const when = new Date(n.time);
            const level = n.level === 'warning' ? 'warn' : n.level;
            addFeed(Number.isNaN(when.getTime()) ? new Date() : when, 'Cell', n.message || '', level);
        });
        Live.on('workspace', () => window.location.reload());
        Live.connect();
    }
    refreshPhases();
    setInterval(refreshPhases, PHASES_REFRESH_MS);
    fallbackStatus();
    fallbackMetrics();
    setInterval(fallbackStatus, FALLBACK_STATUS_MS);
    setInterval(fallbackMetrics, FALLBACK_METRICS_MS);
    pollHub();
    // requestAnimationFrame stops in background tabs and stalls in some kiosk
    // browsers; the interval keeps the picture current there.
    setInterval(render, 200);
    requestAnimationFrame(frame);
})();
