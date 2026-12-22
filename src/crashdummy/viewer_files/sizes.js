// Sliders for the script's sizes. Letting go rebuilds the part and reruns its saved tests.
import { $, make, post, words } from './dom.js';
import { complain, current, entry, model, take } from './app.js';

let controls = {}, shape = '', timer = 0;
export let touched = false; // a control has moved, but its rebuild has not been asked for yet

const near = (a, b) => typeof a === 'number' ? Math.abs(a - b) < 1e-9 : a === b;
const same = (a, b) => { const k = Object.keys(a); return k.length === Object.keys(b).length && k.every(n => n in b && near(a[n], b[n])); };
const list = sizes => Object.entries(sizes).map(([k, v]) => `${words(k).toLowerCase()} ${v}`).join(', ');

function touch() {
  touched = true;
  clearTimeout(timer);
  show();
}

function release() {
  clearTimeout(timer);
  timer = setTimeout(() => { // arrow keys and typing give many changes in a row: wait for the last
    const bad = Object.entries(controls).find(([, c]) => !c.box.checkValidity());
    if (bad) return complain(`${words(bad[0])}: ${bad[1].box.validationMessage}`);
    send(Object.fromEntries(Object.entries(controls).map(([k, c]) => [k, c.read()])));
  }, 450);
}

async function send(sizes) {
  touched = true;
  try {
    const answer = await post('api/build', { design: current.design, sizes, test: current.test });
    touched = false;
    await take(answer);
  } catch (error) { touched = false; show(); complain(error.message); }
}

function row(name, spec) {
  if (spec.kind === 'switch') {
    const box = make('input', { type: 'checkbox', oninput: touch, onchange: release });
    box.setAttribute('role', 'switch');
    controls[name] = { box, read: () => box.checked, write: v => { box.checked = v; } };
    return make('label', { className: 'size' }, make('span', { textContent: words(name) }), box);
  }
  const slider = make('input', { type: 'range', min: spec.min, max: spec.max, step: spec.step });
  const box = make('input', { type: 'number', step: spec.kind === 'whole' ? 1 : 'any', required: true });
  slider.setAttribute('aria-label', `${words(name)}, slider`);
  slider.oninput = () => { box.value = slider.value; touch(); };
  box.oninput = () => { slider.value = box.value; touch(); };
  slider.onchange = box.onchange = release;
  controls[name] = {
    box, read: () => +box.value,
    write: v => { slider.min = Math.min(spec.min, v); slider.max = Math.max(spec.max, v); slider.value = box.value = v; box.value = v; },
  };
  return make('div', { className: 'size' }, make('label', {}, make('span', { textContent: words(name) }), box), slider);
}

/** Draw the panel for a new design, or bring the controls in line with the model on screen. */
export function show() {
  const specs = model.sliders ?? {}, now = JSON.stringify([current.design, specs]);
  if (now !== shape) {
    shape = now;
    controls = {};
    $('sliders').replaceChildren(...Object.entries(specs).map(([n, s]) => row(n, s)));
    if (!Object.keys(specs).length) $('sliders').textContent = model.sliders ? 'This script has no sizes to change.' : 'Build this design again to get its sliders.';
  }
  const building = entry()?.job?.phase === 'building', busy = building || entry()?.job?.phase === 'testing';
  const defaults = model.defaults ?? {}, kept = entry()?.kept ?? {};
  if (!touched && !building) for (const [n, c] of Object.entries(controls)) c.write(model.params[n]);
  for (const [n, c] of Object.entries(controls)) {
    c.box.closest('.size').classList.toggle('changed', !near(c.read(), defaults[n]));
    c.box.title = `The script says ${defaults[n]}`;
  }
  const changed = Object.fromEntries(Object.entries(model.params).filter(([k, v]) => k in defaults && !near(v, defaults[k]) && typeof v !== 'object'));
  $('reset').disabled = !touched && !building && !Object.keys(changed).length;
  $('keep').disabled = touched || busy || same(changed, kept);
  $('kept').textContent = (Object.keys(kept).length ? `Kept: ${list(kept)}. ` : 'Nothing kept yet. ')
    + (Object.keys(kept).length && !Object.keys(changed).length ? 'Keep now to go back to the script’s sizes for good.' : 'Your assistant’s next build uses the sizes you keep. The script itself is not changed.');
}

$('reset').onclick = () => { clearTimeout(timer); send({}); };
$('keep').onclick = () => post('api/keep', { design: current.design, build: model.build }).then(take, e => complain(e.message));
