// Keep versions, and show two side by side. Each side is this same viewer in a frame, told which
// version to load; the frames share one camera and draw bending at one scale, so what differs is the part.
import { $, load, make, post, words } from './dom.js';
import { complain, current, entry, hash, model, source, take } from './app.js';
import { length } from './look.js';

const name = id => id === 'now' ? 'Now' : id;
const sizes = s => Object.entries(s).map(([k, v]) => `${words(k).toLowerCase()} ${v}`).join(', ') || 'the script’s own sizes';
const kilos = g => g >= 1000 ? `${(g / 1000).toFixed(2)} kg` : `${g.toFixed(1)} g`;
let listed = '', drawnFor = '', left = 'v1', right = 'now';

$('keep-version').onclick = () => post('api/version', { design: current.design, build: model.build }).then(take, e => complain(e.message));
$('comparing').onsubmit = e => { e.preventDefault(); go({ left: $('left').value, right: $('right').value }); };
$('compare-close').onclick = () => { go({ left: null, right: null }); };

function go(change) {
  const q = hash();
  for (const [k, v] of Object.entries(change)) v ? q.set(k, v) : q.delete(k);
  location.hash = q;
}

export function show() {
  const now = entry(), busy = ['building', 'testing'].includes(now?.job?.phase), kept = now?.versions ?? [], q = hash();
  $('keep-version').disabled = busy;
  const twin = kept.find(v => v.build === model?.build);
  $('version-help').textContent = busy ? 'Wait until the tests are done.' : twin ? `The part on screen is kept as ${twin.id}.` : 'Keeps this shape with its sizes and test results, so you can compare later changes with it.';
  const state = JSON.stringify([current.design, kept]);
  if (state !== listed) {
    listed = state;
    $('version-list').replaceChildren(...kept.map(v => make('li', {}, make('b', { textContent: v.id }), ` ${v.written}`, make('small', { textContent: sizes(v.sizes) }))));
    $('comparing').hidden = !kept.length;
    const options = chosen => [...kept.map(v => v.id), 'now'].map(id => make('option', { value: id, textContent: name(id), selected: id === chosen }));
    $('left').replaceChildren(...options(kept[0]?.id));
    $('right').replaceChildren(...options('now'));
  }
  const on = q.has('left') && !!now, was = !$('compare').hidden;
  $('compare').hidden = !on;
  if (!on) { if (was) { drawnFor = ''; $('compare').querySelector('.pair').replaceChildren(); $('keep-version').focus(); } return; }
  [left, right] = [q.get('left'), q.get('right') ?? 'now'];
  const wanted = JSON.stringify([left, right, q.get('test'), now.design, now.stamp, kept, busy, length(1)]);
  if (wanted !== drawnFor) { drawnFor = wanted; draw(now, q.get('test'), busy).catch(e => { drawnFor = ''; complain(e.message); }); }
  if (!was) $('compare-close').focus();
}

async function draw(now, test, busy) {
  const wanted = drawnFor, tests = [...new Set([...now.tests, ...now.versions.flatMap(v => v.tests)])].sort();
  const sides = await Promise.all([left, right].map(async id => {
    const from = source(now, id), shape = await load(`${from.base}scene.json`);
    const result = test && from.tests.includes(test) ? await load(`${from.base}${test}.result.json`) : null;
    return { id, shape, result: result?.build === shape.build ? result : null };
  }));
  if (wanted !== drawnFor) return; // something newer is being drawn
  // One bending scale for both, or the stiffer part would look as soft as the other.
  const scales = sides.filter(s => s.result).map(({ shape, result }) => 0.06 * Math.hypot(...shape.parts.find(p => p.label === result.spec.part).size_mm) / (result.max_deflection_mm || 1));
  const box = $('compare');
  box.querySelector('strong').textContent = words(now.design);
  box.querySelector('nav').replaceChildren(...[null, ...tests].map(t => {
    const b = make('button', { textContent: t ? words(t) : 'Model', onclick: () => go({ test: t }) });
    b.setAttribute('aria-current', t === test);
    return b;
  }));
  box.querySelector('.key').hidden = !scales.length;
  box.querySelector('.pair').replaceChildren(...sides.map(({ id, shape, result }) => {
    const address = new URLSearchParams({ design: now.design, embed: 1, ...(id === 'now' ? {} : { version: id }), ...(result ? { test, times: Math.min(...scales) } : {}) });
    const version = now.versions.find(v => v.id === id), changed = Object.fromEntries(Object.entries(shape.params).filter(([k, v]) => v !== shape.defaults[k]));
    const part = result && shape.parts.find(p => p.label === result.spec.part);
    const fact = (title, value, limit = '', bad = false) => make('div', {}, make('dt', { textContent: title }), make('dd', { className: bad ? 'bad' : '' }, value, make('small', { textContent: limit })));
    const facts = [part ? fact(`Mass of ${words(part.label).toLowerCase()}`, kilos(part.mass_g)) : fact('Mass of all parts', kilos(shape.parts.reduce((sum, p) => sum + p.mass_g, 0)))];
    if (result) {
      const { spec, checks } = result;
      facts.push(
        fact('Peak stress', `${result.peak_stress_mpa.toFixed(1)} MPa`, `${(result.material.strength / spec.safety_factor).toFixed(0)} MPa allowed`, !checks.safety_factor),
        fact('Safety factor', result.safety_factor.toFixed(2), `at least ${spec.safety_factor}`, !checks.safety_factor),
        fact('Movement', length(result.max_deflection_mm), `at most ${length(spec.max_deflection)}`, !checks.max_deflection));
    }
    const note = test && !result ? (id === 'now' && busy ? 'Being tested now.' : 'Not tested with this one.') : '', warnings = result?.warnings ?? [];
    return make('section', {},
      make('div', { className: 'facts' },
        make('h2', { textContent: `${name(id)}${result ? `: estimated ${result.verdict.toLowerCase()}` : ''}` }),
        make('small', { textContent: [version?.written, `With ${sizes(changed)}`, note].filter(Boolean).join('. ') }),
        make('dl', {}, ...facts),
        ...(warnings.length ? [make('details', {}, make('summary', { textContent: `${warnings.length} warning${warnings.length > 1 ? 's' : ''}` }), ...warnings.map(w => make('p', { textContent: w })))] : [])),
      make('iframe', { title: `3D view of ${name(id)}`, src: `./#${address}` }));
  }));
}

// ---------- one camera for both frames, which call these ----------
const views = () => [...document.querySelectorAll('.pair iframe')].map(f => f.contentWindow);
window.moved = from => { for (const v of views()) if (v !== from) v.setCamera?.(from.getCamera()); };
window.framed = () => { // both have framed their part: step back as far as the larger one needs
  const all = views().map(v => [v, v.getCamera?.()]).filter(([, c]) => c), far = ([, [p, t]]) => Math.hypot(...p.map((x, i) => x - t[i]));
  if (all.length === 2) { const most = all.reduce((a, b) => far(a) >= far(b) ? a : b); all.forEach(([v]) => v.setCamera(most[1])); }
};
