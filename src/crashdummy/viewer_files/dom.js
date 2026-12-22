export const $ = id => document.getElementById(id);
export const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
export const words = name => { const s = name.replace(/[_-]+/g, ' '); return s[0].toUpperCase() + s.slice(1); };

export const load = async path => { const r = await fetch(path); if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); };

/** Ask the server to change something. The token proves the request comes from this page. */
export async function post(path, data) {
  const token = document.querySelector('meta[name=token]').content;
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Crashdummy-Token': token }, body: JSON.stringify(data) });
  const answer = await r.json();
  if (!r.ok) throw new Error(answer.error);
  return answer;
}
