// Look inside: measure between points, cut a section, pull an assembly apart, choose units.
import * as THREE from 'three';
import { LineMaterial } from './three/addons/lines/LineMaterial.js';
import { LineSegments2 } from './three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from './three/addons/lines/LineSegmentsGeometry.js';
import { $, make, words } from './dom.js';
import { camera, controls, drawnBox, freeCentre, lineMaterial, model, redraw, refresh, reframe, result, scene, stageCentre, stageRadius, stress, tag, untag, world } from './app.js';

// ---------- units ----------
const MM = { mm: 1, in: 25.4 };
let unit = 'mm';
try { unit = localStorage.getItem('unit') in MM ? localStorage.getItem('unit') : 'mm'; } catch { /* storage is blocked */ }
const plain = mm => { const t = (mm / MM[unit]).toFixed(unit === 'mm' ? 2 : 3); return +t ? t : t.replace('-', ''); };
export const length = mm => `${plain(mm)} ${unit}`;
$('unit').value = unit;
$('unit').onchange = () => {
  unit = $('unit').value;
  try { localStorage.setItem('unit', unit); } catch { /* storage is blocked */ }
  redraw();
};

// ---------- where things are drawn: exploded in the model view, bent in the stress view ----------
/** Where a point of the real shape is drawn now. */
export function drawn(part, at) {
  const p = new THREE.Vector3(...at);
  if (!stress) return p.add(world.getObjectByName(part)?.position ?? p.clone().setScalar(0));
  return p.addScaledVector(new THREE.Vector3().fromArray(stress.displacement, 3 * stress.nearest(at)), stress.times);
}

/** Vertices where sharp edges end, branch or turn: the places a person would call corners. */
function corners(group) {
  if (group.userData.corners) return group.userData.corners;
  const { points, pairs } = group.userData, met = new Map(), v = i => new THREE.Vector3().fromArray(points, 3 * i);
  const key = i => [0, 1, 2].map(k => Math.round(points[3 * i + k] * 1e3)).join();
  for (let i = 0; i < pairs.length; i += 2) for (const [a, b] of [[pairs[i], pairs[i + 1]], [pairs[i + 1], pairs[i]]]) {
    const k = key(a);
    if (!met.has(k)) met.set(k, { at: v(a), ways: [] });
    met.get(k).ways.push(v(b).sub(v(a)).normalize());
  }
  const turns = ({ ways }) => ways.length !== 2 || ways[0].dot(ways[1]) > -Math.cos(Math.PI / 6);
  return group.userData.corners = [...met.values()].filter(turns).map(m => m.at.toArray());
}

const ray = new THREE.Raycaster(), hidden = p => section.axis && plane.distanceToPoint(p) < -1e-6;
/** The first surface along the ray that the section has not cut away. */
function firstHit() {
  const groups = world.children.filter(g => g.name && g.visible), meshes = groups.map(g => g.children[0]);
  const sides = meshes.map(m => m.material.side);
  meshes.forEach(m => { m.material.side = THREE.DoubleSide; });
  const hit = ray.intersectObjects(meshes, false).find(h => !hidden(h.point));
  meshes.forEach((m, i) => { m.material.side = sides[i]; });
  if (!hit) return null;
  const group = hit.object.parent;
  // Meeting a surface from inside means the ray came in through the cut face.
  const face = section.axis && hit.face.normal.dot(ray.ray.direction) > 0 && ray.ray.intersectPlane(plane, new THREE.Vector3());
  return { group, point: face || hit.point, hit, face: !!face };
}

/** The point of the real, unloaded and assembled shape under a place on the screen. */
function pick(x, y) {
  const aim = p => ray.setFromCamera(p, camera), spot = new THREE.Vector2(2 * x / innerWidth - 1, 1 - 2 * y / innerHeight);
  aim(spot);
  const found = firstHit(), near = [];
  for (const group of world.children) if (group.name && group.visible) for (const at of corners(group)) {
    const p = drawn(group.name, at), q = p.clone().project(camera);
    const gap = Math.hypot((q.x - spot.x) * innerWidth / 2, (q.y - spot.y) * innerHeight / 2);
    if (gap < 12 && !hidden(p)) near.push({ gap, p, q, at, part: group.name });
  }
  for (const c of near.sort((a, b) => a.gap - b.gap).slice(0, 8)) { // the nearest one that nothing covers
    aim(new THREE.Vector2(c.q.x, c.q.y));
    const first = firstHit();
    if (!first || first.point.distanceTo(ray.ray.origin) > c.p.distanceTo(ray.ray.origin) - stageRadius * 0.004) return { part: c.part, at: c.at, corner: true };
  }
  if (!found) return null;
  const { group, point, hit } = found;
  if (!stress) return { part: group.name, at: point.clone().sub(group.position).toArray() };
  if (found.face) return { inside: true }; // the solver's result covers the surface only
  const { a, b, c } = hit.face, old = [a, b, c].map(i => new THREE.Vector3().fromBufferAttribute(stress.geometry.attributes.position, i));
  const w = THREE.Triangle.getBarycoord(point, ...old, new THREE.Vector3()), at = new THREE.Vector3();
  [a, b, c].forEach((i, k) => at.addScaledVector(new THREE.Vector3().fromArray(stress.points, 3 * stress.source[i]), w.getComponent(k)));
  return { part: group.name, at: at.toArray() };
}

// ---------- picking, by mouse or by keyboard ----------
let tool = null;
const tools = {};
/** Register something that uses picked points: {button, start, picked, stop}. */
export function addTool(name, actions) {
  tools[name] = actions;
  actions.button.onclick = () => use(tool === name ? null : name);
}
export function use(name) {
  if (tool) tools[tool].stop?.();
  tool = name;
  for (const [n, t] of Object.entries(tools)) t.button.setAttribute('aria-pressed', n === name);
  document.body.classList.toggle('picking', !!name);
  if (name) tools[name].start?.();
}
function pickAt(x, y) {
  const p = pick(x, y);
  if (p?.inside) tools[tool].say('Pick on the outer surface: the stress view has no data inside.');
  else if (p) tools[tool].picked(p);
  else tools[tool].say('Nothing there. Pick a point on the model.');
}
let down = null;
$('view').addEventListener('pointerdown', e => { down = e.button === 0 ? [e.clientX, e.clientY] : null; });
$('view').addEventListener('pointerup', e => {
  if (tool && down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) pickAt(e.clientX, e.clientY);
  down = null;
});
$('view').addEventListener('keydown', e => { if (tool && e.key === 'Enter') { e.preventDefault(); pickAt(...freeCentre()); } });
addEventListener('keydown', e => { if (tool && e.key === 'Escape') { tools[tool].button.focus(); use(null); } });

// ---------- measure ----------
let points = [], labels = [], ruler = null;
const rulerMaterial = new LineMaterial({ color: '#1565c0', linewidth: 2.2, depthTest: false, transparent: true });
function clearRuler() {
  labels.forEach(untag);
  labels = [];
  if (ruler) { scene.remove(ruler); ruler.geometry.dispose(); ruler = null; }
}
function measured() {
  clearRuler();
  const [a, b] = points, out = $('measured');
  points.forEach((p, i) => { p.tag = tag('AB'[i], 'point'); labels.push(p.tag); });
  if (!b) out.replaceChildren(make('p', { textContent: a ? `First point on ${words(a.part).toLowerCase()}${a.corner ? ', at a corner' : ''}. Pick the second.` : tool === 'measure' ? 'Pick two points. Close to a corner, the point snaps to it.' : '' }));
  else {
    const d = b.at.map((v, i) => v - a.at[i]);
    labels.push(b.span = tag(length(Math.hypot(...d)), 'span'));
    ruler = new LineSegments2(new LineSegmentsGeometry().setPositions([0, 0, 0, 0, 0, 0]), rulerMaterial);
    ruler.renderOrder = 1e4;
    ruler.frustumCulled = false;
    scene.add(ruler);
    const rows = [['Distance', Math.hypot(...d)], ...d.map((v, i) => [`Along ${'xyz'[i]}`, v])];
    out.replaceChildren(
      make('dl', {}, ...rows.flatMap(([k, v]) => [make('dt', { textContent: k }), make('dd', { textContent: length(v) })])),
      make('p', { textContent: `${points.map(p => p.corner ? 'Corner' : 'Surface').join(' to ').toLowerCase().replace(/^./, c => c.toUpperCase())}. ${stress ? 'Measured on the unloaded shape.' : 'Measured as assembled.'}` }));
  }
  $('unmeasure').hidden = !a;
  place();
}
addTool('measure', {
  button: $('measure'),
  start: () => { points = []; measured(); },
  stop: () => { if (points.length < 2) { points = []; tool = null; measured(); } },
  picked: p => { points = points.length === 2 ? [p] : [...points, p]; measured(); },
  say: text => { $('measured').replaceChildren(make('p', { textContent: text })); },
});
$('unmeasure').onclick = () => { points = []; measured(); };

export const whenPlaced = [];
/** Put everything that is pinned to the model where the model is drawn now. */
export function place() {
  const ends = points.map(p => p.tag.place.copy(drawn(p.part, p.at)));
  if (ends.length === 2 && ruler) {
    ruler.geometry.setPositions(ends.flatMap(e => e.toArray()));
    points[1].span.place.lerpVectors(...ends, 0.5);
  }
  whenPlaced.forEach(f => f());
  stress?.markers.forEach(m => { m.object.visible = !hidden(m.object.position); }); // no arrows on what is cut away
  refresh();
}

// ---------- section: each part's cut is filled by counting the surfaces in front of and behind it ----------
const plane = new THREE.Plane(), section = { axis: null, at: 0, flip: false };
function filling(group, order) {
  const { material, geometry } = group.children[0], look = model.looks[model.parts.find(p => p.label === group.name).look].values;
  const count = (side, operation) => {
    const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      side, clippingPlanes: [plane], colorWrite: false, depthWrite: false, depthTest: false, stencilWrite: true,
      stencilFunc: THREE.AlwaysStencilFunc, stencilFail: operation, stencilZFail: operation, stencilZPass: operation }));
    mesh.renderOrder = order;
    return mesh;
  };
  const size = stageRadius * 8, sheet = new THREE.PlaneGeometry(size, size), uv = sheet.attributes.uv;
  uv.array.forEach((v, i) => { uv.array[i] = v * size / 260; });
  const cap = new THREE.Mesh(sheet, new THREE.MeshStandardMaterial({
    side: THREE.DoubleSide, roughness: 0.8, map: stress ? null : material.map, stencilWrite: true, stencilFunc: THREE.NotEqualStencilFunc }));
  if (stress) cap.material.color.set('#8f989f');
  else cap.material.color.setRGB(...(look.color ?? [0.8, 0.8, 0.8]));
  cap.renderOrder = order + 0.5;
  cap.receiveShadow = true;
  cap.onAfterRender = r => r.clearStencil();
  return [count(THREE.BackSide, THREE.IncrementWrapStencilOp), count(THREE.FrontSide, THREE.DecrementWrapStencilOp), cap];
}

/** Draw the section as chosen. `fresh` rebuilds the fillings, for new geometry or another axis. */
function cut(fresh = false) {
  const { axis } = section, on = !!axis, groups = world.children.filter(g => g.name);
  for (const b of $('axes').children) b.setAttribute('aria-pressed', b.value === (axis ?? ''));
  $('cutting').hidden = !on;
  if (fresh) groups.forEach((g, i) => {
    for (const extra of g.children.slice(2)) { g.remove(extra); extra.material.dispose(); if (extra.geometry !== g.children[0].geometry) extra.geometry.dispose(); }
    if (on) g.add(...filling(g, i + 1));
    g.children[0].material.clippingPlanes = on ? [plane] : null;
    g.children[0].material.clipShadows = on;
  });
  lineMaterial.clippingPlanes = on ? [plane] : null;
  if (on) {
    const box = drawnBox(), low = box.min[axis], high = box.max[axis], way = new THREE.Vector3();
    section.at = Math.min(Math.max(section.at, low), high);
    way[axis] = section.flip ? 1 : -1;
    plane.set(way, section.flip ? -section.at : section.at);
    Object.assign($('cut'), { min: low, max: high, step: (high - low) / 400, value: section.at });
    Object.assign($('cut-at'), { min: plain(low), max: plain(high), step: 'any', value: plain(section.at) });
    $('cut-unit').textContent = unit;
    $('flip').checked = section.flip;
    for (const g of groups) if (g.children[4]) {
      const cap = g.children[4];
      cap.position.copy(plane.projectPoint(stageCentre, new THREE.Vector3())).sub(g.position);
      cap.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), way);
    }
  }
  place();
}
$('axes').replaceChildren(...[['', 'Off'], ['x', 'x'], ['y', 'y'], ['z', 'z']].map(([value, text]) => make('button', { value, textContent: text, onclick: () => {
  section.axis = value || null;
  if (value) {
    section.at = drawnBox().getCenter(new THREE.Vector3())[value];
    section.flip = camera.position[value] < section.at; // take away the side nearer the camera
  }
  cut(true);
} })));
$('cut').oninput = () => { section.at = +$('cut').value; cut(); };
$('cut-at').onchange = () => { section.at = +$('cut-at').value * MM[unit]; cut(); };
$('flip').onchange = () => { section.flip = $('flip').checked; cut(); };

// ---------- explode ----------
function explode() {
  const far = stress ? 0 : +$('explode').value, box = p => new THREE.Box3().setFromBufferAttribute(p.children[0].geometry.attributes.position);
  const groups = world.children.filter(g => g.name), all = new THREE.Box3();
  groups.forEach(g => all.union(box(g)));
  const middle = all.getCenter(new THREE.Vector3());
  for (const g of groups) box(g).getCenter(g.position).sub(middle).multiplyScalar(far);
}
$('explode').oninput = () => { explode(); reframe(); cut(); };

let design = null;
/** New geometry is on screen: apply what is chosen here to it. */
export function apply(newShape) {
  $('exploding').hidden = !!stress || model.parts.length < 2;
  $('look-note').textContent = result ? 'Colours show stress on the surface. The cut face is plain, because the solver’s result covers the surface only.' : '';
  if (newShape) points = [];
  if (design !== model.design) { section.axis = null; $('explode').value = 0; }
  design = model.design;
  explode();
  measured();
  cut(true);
}
export const bent = () => cut();
