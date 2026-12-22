// Notes pinned to spots on the model. Their text only ever becomes text, never HTML.
import { $, make, post, words } from './dom.js';
import { complain, current, entry, model, tag, take, untag, world } from './app.js';
import { addTool, drawn, length, use, whenPlaced } from './look.js';

let spot = null, pinned = [], listed = '';
const where = n => `${words(n.part)} at ${n.at.map(v => length(v)).join(', ')}`;
const otherSizes = n => Object.entries(n.sizes).filter(([k, v]) => model.params[k] !== v).map(([k, v]) => `${words(k).toLowerCase()} ${v}`);

addTool('note', {
  button: $('note'),
  start: () => help('Pick a spot on the model.'),
  stop: () => help(),
  picked: p => { spot = p; $('note-spot').textContent = where(p); $('note-form').hidden = false; use(null); pins(); $('note-text').focus(); },
  say: text => help(text),
});
function help(text) { $('note-help').textContent = text ?? (entry()?.notes.length ? '' : 'Leave a note on the model. Your assistant can read it and mark it done.'); }
function close() { spot = null; $('note-form').hidden = true; $('note-text').value = ''; pins(); $('note').focus(); }

$('note-cancel').onclick = close;
$('note-form').onsubmit = async e => {
  e.preventDefault();
  try {
    const answer = await post('api/note', { design: current.design, build: model.build, part: spot.part, at: spot.at, text: $('note-text').value });
    close();
    await take(answer);
  } catch (error) { complain(error.message); }
};

/** One number on the model for each open note on a part that is showing, and for the spot just picked. */
function pins() {
  pinned.forEach(untag);
  const showing = n => world.getObjectByName(n.part)?.visible;
  pinned = [...(entry()?.notes ?? []).filter(n => !n.done), ...(spot ? [{ ...spot, id: '…' }] : [])].filter(showing).map(n => {
    const pin = tag(n.id, 'note');
    pin.place.copy(drawn(n.part, n.at));
    return pin;
  });
}
whenPlaced.push(pins);

export function show() {
  const all = entry()?.notes ?? [], now = JSON.stringify([current.design, model.build, all, length(1)]);
  if (now === listed) return;
  if (JSON.parse(listed || '[]')[1] !== model.build && spot) close(); // the spot was on a shape that is gone
  listed = now;
  const item = n => {
    const other = otherSizes(n), mark = async () => post('api/note/done', { design: current.design, id: n.id, done: !n.done }).then(take, e => complain(e.message));
    return make('li', {}, make('b', { textContent: n.id }), n.text, make('small', { textContent: where(n) }),
      ...(other.length ? [make('small', { textContent: `Written when ${other.join(', ')}` })] : []),
      make('button', { textContent: n.done ? 'Open again' : 'Mark done', ariaLabel: `${n.done ? 'Open note' : 'Mark note'} ${n.id} ${n.done ? 'again' : 'done'}`, onclick: mark }));
  };
  const done = all.filter(n => n.done);
  $('note-list').replaceChildren(...all.filter(n => !n.done).map(item));
  $('note-old').hidden = !done.length;
  $('note-old').querySelector('summary').textContent = `${done.length} done`;
  $('note-old').querySelector('ol').replaceChildren(...done.map(item));
  help();
  pins();
}
