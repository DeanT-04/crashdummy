import * as THREE from 'three';
import { OrbitControls } from './three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from './three/addons/environments/RoomEnvironment.js';
import { LineSegments2 } from './three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from './three/addons/lines/LineSegmentsGeometry.js';
import { LineMaterial } from './three/addons/lines/LineMaterial.js';

const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
const words = name => { const s = name.replace(/[_-]+/g, ' '); return s[0].toUpperCase() + s.slice(1); };
const unpack = (text, Type) => new Type(Uint8Array.from(atob(text), c => c.charCodeAt(0)).buffer);
const V = (...v) => new THREE.Vector3(...v);

// ---------- stage ----------
const renderer = new THREE.WebGLRenderer({ canvas: $('view'), antialias: true, powerPreference: 'high-performance' });
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.toneMapping = THREE.NeutralToneMapping;
const scene = new THREE.Scene();
scene.up.set(0, 0, 1);
const camera = new THREE.PerspectiveCamera(28, 1, 1, 10000);
camera.up.set(0, 0, 1);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.12;

const room = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.03).texture;
scene.environment = room;
scene.environmentRotation.set(Math.PI / 2, 0, 0.6);
const BACKDROP = new THREE.Color('#dfe3e6');
scene.background = BACKDROP;

const key = new THREE.DirectionalLight('#fff4e6', 2.3), sky = new THREE.DirectionalLight('#e8f0fa', 1.5);
for (const light of [key, sky]) {
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  light.shadow.radius = 1.5;
  scene.add(light, light.target);
}
const ground = new THREE.Mesh(new THREE.CircleGeometry(1, 96), new THREE.ShadowMaterial({ opacity: 0.32 }));
ground.receiveShadow = true;
scene.add(ground);
const world = new THREE.Group();
scene.add(world);

// ---------- soft light: while the camera rests, average many frames, each with the lights
// moved a little. The key light becomes a wide lamp and the sky light a whole dome, so
// shadows soften and corners darken the way they do in a room. ----------
const SAMPLES = 96;
const frame = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
const total = new THREE.WebGLRenderTarget(1, 1, { type: THREE.FloatType, depthBuffer: false });
const quadCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
const quad = (texture, options) => new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshBasicMaterial({ map: texture, depthTest: false, depthWrite: false, ...options }));
const add = quad(frame.texture, { transparent: true, toneMapped: false }), show = quad(total.texture, {});
let samples = 0, stageRadius = 1, stageCentre = V();
const KEY = V(0.62, 0.78, 1.0).normalize();
const halton = (i, base) => { let f = 1, r = 0; while (i) { f /= base; r += f * (i % base); i = Math.floor(i / base); } return r; };

function aim(light, direction) {
  light.target.position.copy(stageCentre);
  light.position.copy(stageCentre).addScaledVector(direction, stageRadius * 3);
}

function draw() {
  const u = halton(samples, 2), v = halton(samples, 3), turn = 2 * Math.PI * v;
  const side = V().crossVectors(KEY, camera.up).normalize(), rise = V().crossVectors(side, KEY);
  const wide = samples ? 0.16 * Math.sqrt(u) : 0;
  aim(key, KEY.clone().addScaledVector(side, wide * Math.cos(turn)).addScaledVector(rise, wide * Math.sin(turn)));
  const height = samples ? Math.sqrt(1 - 0.94 * u) : 0.9, flat = Math.sqrt(1 - height * height); // cosine-weighted dome
  aim(sky, V(flat * Math.cos(turn), flat * Math.sin(turn), height));
  const { width, height: tall } = frame;
  if (samples) camera.setViewOffset(width, tall, halton(samples, 5) - 0.5, halton(samples, 7) - 0.5, width, tall);
  renderer.setRenderTarget(frame);
  renderer.render(scene, camera);
  camera.clearViewOffset();
  add.material.opacity = 1 / (samples + 1);
  renderer.autoClear = false;
  renderer.setRenderTarget(total);
  renderer.render(add, quadCamera);
  renderer.setRenderTarget(null);
  renderer.render(show, quadCamera);
  renderer.autoClear = true;
  samples++;
}
const refresh = () => { samples = 0; };

function resize() {
  const { innerWidth: w, innerHeight: h } = window;
  if (!w || !h) return;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(w, h, false);
  const size = renderer.getDrawingBufferSize(new THREE.Vector2());
  frame.setSize(size.x, size.y);
  total.setSize(size.x, size.y);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  refresh();
}
addEventListener('resize', resize);
controls.addEventListener('change', refresh);

// ---------- geometry ----------
/** Pairs of vertices along sharp or open edges. Vertices at one place count as one. */
function sharpEdges(points, triangles, degrees = 22) {
  const seen = new Map(), edges = new Map(), id = new Uint32Array(points.length / 3);
  for (let i = 0; i < id.length; i++) {
    const place = [0, 1, 2].map(k => Math.round(points[3 * i + k] * 1e3)).join();
    if (!seen.has(place)) seen.set(place, i);
    id[i] = seen.get(place);
  }
  const a = V(), b = V(), c = V(), limit = Math.cos(degrees * Math.PI / 180);
  for (let t = 0; t < triangles.length; t += 3) {
    const corner = [triangles[t], triangles[t + 1], triangles[t + 2]];
    a.fromArray(points, 3 * corner[0]); b.fromArray(points, 3 * corner[1]); c.fromArray(points, 3 * corner[2]);
    const normal = b.clone().sub(a).cross(c.sub(a)).normalize();
    if (!normal.lengthSq()) continue;
    for (let k = 0; k < 3; k++) {
      const p = corner[k], q = corner[(k + 1) % 3], name = id[p] < id[q] ? id[p] + '_' + id[q] : id[q] + '_' + id[p];
      const other = edges.get(name);
      if (other) other.sharp = other.normal.dot(normal) < limit;
      else edges.set(name, { p, q, normal, sharp: true });
    }
  }
  return [...edges.values()].filter(e => e.sharp).flatMap(e => [e.p, e.q]);
}

const at = (points, index) => { const out = new Float32Array(index.length * 3); index.forEach((v, i) => out.set(points.subarray(3 * v, 3 * v + 3), 3 * i)); return out; };
const lineMaterial = new LineMaterial({ color: '#14181c', linewidth: 1.15, transparent: true, opacity: 0.62 });
function lines(points, pairs) {
  const object = new LineSegments2(new LineSegmentsGeometry().setPositions(at(points, pairs)), lineMaterial);
  object.userData = { pairs };
  return object;
}

/** Texture coordinates in millimetres, projected along each triangle's main direction. */
function boxMap(geometry, tile) {
  const flat = geometry.toNonIndexed(), p = flat.attributes.position.array, uv = new Float32Array(p.length / 3 * 2);
  const a = V(), b = V(), c = V();
  for (let t = 0; t < p.length; t += 9) {
    a.fromArray(p, t); b.fromArray(p, t + 3).sub(a); c.fromArray(p, t + 6).sub(a);
    const n = b.cross(c).toArray().map(Math.abs), axis = n.indexOf(Math.max(...n));
    for (let k = 0; k < 3; k++) {
      const [x, y, z] = [p[t + 3 * k], p[t + 3 * k + 1], p[t + 3 * k + 2]];
      uv.set([[y, z], [x, z], [x, y]][axis].map(v => v / tile), t / 3 * 2 + 2 * k);
    }
  }
  return flat.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
}

function surfaceMaterial(look) {
  const { color = [0.8, 0.8, 0.8], ...values } = look.values, textures = look.textures ?? {};
  const material = new THREE.MeshPhysicalMaterial({ polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
  for (const [name, value] of Object.entries(values)) {
    if (material[name]?.isColor) material[name].setRGB(...value);
    else if (name in material && typeof value === 'number') material[name] = value;
  }
  material.color.setRGB(...color);
  if (!textures.roughness) material.roughness = Math.max(material.roughness, material.metalness > 0.5 ? 0.28 : 0.2);
  for (const [slot, name] of [['map', 'color'], ['roughnessMap', 'roughness'], ['normalMap', 'normal'], ['metalnessMap', 'metalness']]) {
    if (!textures[name]) continue;
    const texture = new THREE.TextureLoader().load(textures[name], refresh);
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.anisotropy = 8;
    if (slot === 'map') texture.colorSpace = THREE.SRGBColorSpace;
    material[slot] = texture;
  }
  return material;
}

// ---------- stress colours ----------
const STOPS = ['#27408b', '#2f7fb8', '#3fb39d', '#a5cf5a', '#f4d03f', '#f08a2c', '#cf2e24'].map(c => new THREE.Color(c));
const OVER = new THREE.Color('#7a0f3c');
function stressColour(share, out) {
  if (share > 1) return out.copy(OVER);
  const x = Math.max(share, 0) * (STOPS.length - 1), i = Math.min(Math.floor(x), STOPS.length - 2);
  return out.lerpColors(STOPS[i], STOPS[i + 1], x - i);
}

// ---------- views ----------
let designs = [], current = {}, model = null, result = null, stress = null, tags = [];
const hash = () => new URLSearchParams(location.hash.slice(1));
const load = async path => { const r = await fetch(path); if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); };

function empty() {
  world.traverse(o => { o.geometry?.dispose(); if (o.material !== lineMaterial) { for (const v of Object.values(o.material ?? {})) if (v?.isTexture) v.dispose(); o.material?.dispose?.(); } });
  world.clear();
  tags.forEach(t => t.element.remove());
  tags = [];
  stress = null;
}

function partMeshes() {
  const materials = Object.fromEntries(Object.entries(model.looks).map(([k, look]) => [k, surfaceMaterial(look)]));
  for (const part of model.parts) {
    const points = unpack(part.points, Float32Array), triangles = unpack(part.triangles, Uint32Array);
    let geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(points, 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(unpack(part.normals, Float32Array), 3));
    geometry.setIndex(new THREE.BufferAttribute(triangles, 1));
    if (Object.keys(model.looks[part.look].textures ?? {}).length) geometry = boxMap(geometry, 260);
    const mesh = new THREE.Mesh(geometry, materials[part.look]);
    mesh.castShadow = mesh.receiveShadow = true;
    const group = new THREE.Group().add(mesh, lines(points, sharpEdges(points, triangles)));
    group.name = part.label;
    group.visible = !result || part.label === result.spec.part;
    world.add(group);
  }
}

function stressMesh() {
  const s = result.surface, points = unpack(s.points, Float32Array), triangles = unpack(s.triangles, Uint32Array), face = unpack(s.face, Uint32Array);
  // Give each CAD face its own vertices, so shading stays crisp where faces meet.
  const own = new Map(), source = [], index = triangles.map((v, i) => {
    const name = face[Math.floor(i / 3)] * 1e7 + v;
    if (!own.has(name)) { own.set(name, source.length); source.push(v); }
    return own.get(name);
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(source.length * 3), 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(new Float32Array(source.length * 3), 3));
  geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(index), 1));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: '#d2d2d2', vertexColors: true, roughness: 0.9, envMapIntensity: 0.4, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
  mesh.castShadow = mesh.receiveShadow = true;
  const outline = lines(points, sharpEdges(points, triangles));
  world.getObjectByName(result.spec.part).clear().add(mesh, outline);

  const displacement = unpack(s.displacement, Float32Array), mises = unpack(s.mises, Float32Array);
  let most = 0;
  for (let i = 0; i < displacement.length; i += 3) most = Math.max(most, Math.hypot(...displacement.subarray(i, i + 3)));
  const box = new THREE.Box3().setFromArray(points), size = box.getSize(V()).length();
  stress = { points, displacement, mises, source, geometry, outline, auto: 0.06 * size / (most || 1), size, markers: [] };

  const nearest = p => { let best = 0, gap = Infinity; for (let i = 0; i < points.length; i += 3) { const d = Math.hypot(points[i] - p[0], points[i + 1] - p[1], points[i + 2] - p[2]); if (d < gap) { gap = d; best = i / 3; } } return best; };
  const solid = colour => new THREE.MeshStandardMaterial({ color: colour, roughness: 0.45 });
  const materials = { load: solid('#d9480f'), fixed: solid('#30363c') };
  const long = size * 0.11, held = result.markers.filter(m => m.kind === 'fixed');
  for (const m of result.markers) {
    const normal = V(...m.normal), pushing = m.kind === 'load' ? V(...m.force).normalize() : normal.clone().negate();
    // Draw an arrow outside the part: its tip touches the surface, or its tail if it pulls away.
    const pulls = m.kind === 'load' && pushing.dot(normal) > 0.3;
    const across = 2 * Math.max(...m.points.map(p => V(...p).distanceTo(V(...m.points[0])))) / Math.sqrt(3);
    m.points.forEach((p, i) => {
      const arrow = new THREE.Group(), tip = m.kind === 'load' ? long * 0.3 : Math.min(long * 0.2, across * 0.32 || Infinity), shaft = m.kind === 'load' ? long - tip : 0;
      const head = new THREE.Mesh(new THREE.ConeGeometry(tip * (m.kind === 'load' ? 0.34 : 0.4), tip, 24), materials[m.kind]);
      head.position.y = -tip / 2;
      arrow.add(head);
      if (shaft) { const rod = new THREE.Mesh(new THREE.CylinderGeometry(tip * 0.12, tip * 0.12, shaft, 16), materials[m.kind]); rod.position.y = -tip - shaft / 2; arrow.add(rod); }
      if (pulls) arrow.children.forEach(c => { c.position.y += long; });
      arrow.children.forEach(c => { c.castShadow = true; });
      arrow.quaternion.setFromUnitVectors(V(0, 1, 0), pushing);
      world.add(arrow);
      const text = m.kind === 'load' ? `${words(m.name)} ${+Math.hypot(...m.force).toFixed(1)} N` : `Held in ${held.length} place${held.length > 1 ? 's' : ''}`;
      stress.markers.push({ object: arrow, home: V(...p), vertex: nearest(p), tag: i === 0 && (m.kind === 'load' || m === held[0]) ? tag(text, m.kind) : null, reach: pushing.clone().multiplyScalar(pulls ? long : -(shaft + tip)) });
    });
  }
  const spot = new THREE.Object3D();
  world.add(spot);
  stress.markers.push({ object: spot, home: V(...result.peak_at), vertex: nearest(result.peak_at), tag: tag(`Peak ${result.peak_stress_mpa.toFixed(0)} MPa`, 'peak'), reach: V() });
}

function tag(text, kind) {
  const element = make('span', { textContent: text, className: kind });
  $('tags').append(element);
  const entry = { element, place: V() };
  tags.push(entry);
  return entry;
}

/** Apply the bending and colour controls to the stress view. */
function bend() {
  if (!stress) return;
  const times = +$('bend').value * stress.auto, { points, displacement, mises, source, geometry } = stress;
  const moved = points.map((v, i) => v + times * displacement[i]), position = geometry.attributes.position, colour = geometry.attributes.color;
  const allowed = result.material.strength / result.spec.safety_factor, top = $('to-peak').checked ? result.peak_stress_mpa : allowed, c = new THREE.Color();
  source.forEach((v, i) => { position.setXYZ(i, moved[3 * v], moved[3 * v + 1], moved[3 * v + 2]); stressColour(mises[v] / top, c); colour.setXYZ(i, c.r, c.g, c.b); });
  position.needsUpdate = colour.needsUpdate = true;
  geometry.computeVertexNormals();
  geometry.computeBoundingSphere();
  stress.outline.geometry.setPositions(at(moved, stress.outline.userData.pairs));
  for (const m of stress.markers) {
    m.object.position.copy(m.home).addScaledVector(V().fromArray(displacement, 3 * m.vertex), times);
    m.tag?.place.copy(m.object.position).add(m.reach);
  }
  $('times').textContent = `${times < 10 ? times.toFixed(1) : times.toFixed(0)}×`;
  const g = $('ramp').getContext('2d'), over = !$('to-peak').checked;
  for (let x = 0; x < 256; x++) { g.fillStyle = `#${(over && x > 238 ? OVER : stressColour(x / (over ? 238 : 255), c)).getHexString()}`; g.fillRect(x, 0, 1, 1); }
  const span = over ? 93 : 100;
  $('ticks').replaceChildren(...[0, 0.5, 1].map(f => { const s = make('span', { textContent: `${(top * f).toFixed(0)}${f === 1 ? (over ? ' MPa allowed' : ' MPa') : ''}` }); s.style.left = `${f === 1 && over ? 100 : f * span}%`; return s; }));
  refresh();
}

function panels(entry) {
  const button = (name, test) => {
    const b = make('button', { onclick: () => go({ test }) }, name);
    b.setAttribute('aria-current', (test ?? '') === (current.test ?? ''));
    return b;
  };
  $('tabs').replaceChildren(button('Model'), ...entry.tests.map(t => {
    const b = button(words(t), t);
    if (verdicts[t]) b.prepend(make('span', { className: `dot ${verdicts[t].toLowerCase()}`, title: verdicts[t] }));
    return b;
  }));
  $('parts').replaceChildren(...model.parts.map(part => {
    const look = model.looks[part.look], swatch = make('i'), group = world.getObjectByName(part.label);
    if (look.textures?.color) swatch.style.background = `url(${look.textures.color}) center/60px`;
    else swatch.style.background = `#${new THREE.Color().setRGB(...(look.values.color ?? [0.8, 0.8, 0.8])).getHexString()}`;
    const b = make('button', { title: words(part.material), onclick: () => { group.visible = !group.visible; b.setAttribute('aria-pressed', group.visible); refresh(); } },
      swatch, words(part.label), make('small', { textContent: part.mass_g >= 1000 ? `${(part.mass_g / 1000).toFixed(2)} kg` : `${part.mass_g.toFixed(0)} g` }));
    b.setAttribute('aria-pressed', group.visible);
    return b;
  }));
  $('results').hidden = $('legend').hidden = !result;
  if (!result) return;
  const r = result, s = r.spec, allowed = r.material.strength / s.safety_factor;
  const check = (ok, value, limit, used) => {
    const bar = make('i'); bar.style.width = `${Math.min(100, 100 * used)}%`;
    return make('div', { className: ok ? 'check' : 'check bad' }, make('span', { textContent: ok ? 'Pass' : 'Fail' }), make('b', { textContent: value }), make('div', { className: 'bar' }, bar), make('small', { textContent: limit }));
  };
  const facts = [
    ['Peak stress', `${r.peak_stress_mpa.toFixed(1)} MPa`],
    ['Yield strength', `${r.material.strength} MPa`],
    ['Material', words(r.material.name)],
    ...s.loads.map(l => [words(l.name), `${+Math.hypot(...l.force).toFixed(1)} N`]),
    ...Object.entries(r.reactions_n).map(([n, f]) => [`Holds at ${words(n).toLowerCase()}`, `${Math.hypot(...f).toFixed(0)} N`]),
    ['Mesh', `${r.mesh.elements.toLocaleString()} elements, ${r.mesh.size_mm} mm`],
    ['Peak vs coarser mesh', `${r.peak_change_from_coarser_mesh_pct > 0 ? '+' : ''}${r.peak_change_from_coarser_mesh_pct}%`],
  ];
  $('results').replaceChildren(
    make('h1', { textContent: r.verdict === 'PASS' ? 'Estimated pass' : 'Estimated fail', className: r.verdict.toLowerCase() }),
    make('p', { textContent: s.notes }),
    check(r.checks.safety_factor, `${r.safety_factor.toFixed(2)} safety factor`, `at least ${s.safety_factor} needed, so ${allowed.toFixed(0)} MPa allowed`, r.peak_stress_mpa / allowed),
    check(r.checks.max_deflection, `${r.max_deflection_mm.toFixed(2)} mm movement`, `at most ${s.max_deflection} mm allowed`, r.max_deflection_mm / s.max_deflection),
    make('dl', {}, ...facts.flatMap(([k, v]) => [make('dt', { textContent: k }), make('dd', { textContent: v })])),
    ...(Math.abs(r.peak_change_from_coarser_mesh_pct) > 10 ? [make('p', { textContent: 'The peak still moves with mesh size, so treat it as uncertain.' })] : []),
    make('p', { textContent: r.note }));
}

/** Set the light, ground and shadow size to fit what is shown, and optionally the camera. */
function fit(placeCamera) {
  const box = new THREE.Box3();
  world.children.forEach(o => { if (o.visible && o.name) box.expandByObject(o); });
  if (box.isEmpty()) return;
  box.getCenter(stageCentre);
  stageRadius = box.getSize(V()).length() / 2;
  for (const light of [key, sky]) {
    const c = light.shadow.camera, r = stageRadius * 1.25;
    Object.assign(c, { left: -r, right: r, top: r, bottom: -r, near: stageRadius, far: stageRadius * 5 });
    c.updateProjectionMatrix();
    light.shadow.normalBias = stageRadius * 0.0012;
  }
  ground.position.set(stageCentre.x, stageCentre.y, box.min.z - stageRadius * (result ? 0.12 : 0.002));
  ground.scale.setScalar(stageRadius * 12);
  camera.near = stageRadius / 50; camera.far = stageRadius * 40;
  if (placeCamera) {
    const q = hash(), view = model.view ?? [35, 20], az = (+(q.get('az') ?? view[0])) * Math.PI / 180, el = (+(q.get('el') ?? view[1])) * Math.PI / 180;
    const out = V(Math.sin(az) * Math.cos(el), Math.cos(az) * Math.cos(el), Math.sin(el)), right = V().crossVectors(camera.up, out).normalize(), top = V().crossVectors(out, right);
    // Close enough that every corner of the box just fits between the panels.
    const tall = Math.tan(camera.fov * Math.PI / 360) * 0.8, wide = Math.tan(camera.fov * Math.PI / 360) * camera.aspect * (innerWidth > 1000 ? 0.66 : 0.9);
    let distance = 0;
    for (let i = 0; i < 8; i++) {
      const corner = V(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(stageCentre);
      distance = Math.max(distance, corner.dot(out) + Math.max(Math.abs(corner.dot(right)) / wide, Math.abs(corner.dot(top)) / tall));
    }
    controls.target.copy(stageCentre);
    camera.position.copy(stageCentre).addScaledVector(out, distance);
  }
  camera.updateProjectionMatrix();
  controls.update();
  refresh();
}

let verdicts = {}, showing = 0;
async function open(placeCamera) {
  const turn = ++showing, q = hash();
  const entry = designs.find(d => d.design === q.get('design')) ?? designs[0];
  $('message').textContent = entry ? '' : 'Nothing is built yet. Build a design and it will appear here.';
  if (!entry) return;
  const test = entry.tests.includes(q.get('test')) ? q.get('test') : null, base = `builds/${entry.design}/`;
  try {
    const sameModel = model && current.design === entry.design && current.stamp === entry.stamp;
    const [m, ...all] = await Promise.all([sameModel ? model : load(base + 'scene.json'), ...entry.tests.map(t => load(`${base}${t}.result.json`))]);
    if (turn !== showing) return;
    model = m;
    verdicts = Object.fromEntries(all.map(r => [r.test, r.verdict]));
    result = all.find(r => r.test === test) ?? null;
  } catch (error) { $('message').textContent = `Could not load this design (${error.message}).`; return; }
  current = { design: entry.design, test, stamp: entry.stamp };
  $('design').replaceChildren(...designs.map(d => make('option', { value: d.design, textContent: words(d.design), selected: d === entry })));
  document.title = `${words(entry.design)}${test ? `: ${words(test)}` : ''} | Strutwright`;
  empty();
  partMeshes();
  if (result) { stressMesh(); bend(); }
  panels(entry);
  fit(placeCamera);
}
function go(change) {
  const q = new URLSearchParams({ design: current.design, ...(current.test ? { test: current.test } : {}) });
  for (const [k, v] of Object.entries(change)) v ? q.set(k, v) : q.delete(k);
  location.hash = q;
}
$('design').onchange = e => go({ design: e.target.value, test: null });
$('bend').oninput = $('to-peak').onchange = bend;
addEventListener('hashchange', () => open(true));

async function watch() {
  try {
    designs = await load('api/designs');
    const now = designs.find(d => d.design === current.design);
    if (!current.design || now?.stamp !== current.stamp) await open(!current.design);
  } catch { /* the server stopped; keep showing what we have */ }
  setTimeout(watch, 2000);
}

const seen = V();
renderer.setAnimationLoop(() => {
  controls.update();
  // A few samples per frame keeps turning smooth; a still picture needs them all at once.
  for (let n = hash().has('still') ? SAMPLES : samples ? 3 : 1; n && samples < SAMPLES && frame.width > 1; n--) draw();
  for (const { element, place } of tags) {
    seen.copy(place).project(camera);
    element.style.transform = `translate(${(seen.x + 1) / 2 * innerWidth}px,${(1 - seen.y) / 2 * innerHeight}px) translate(-50%,-130%)`;
  }
});
resize();
watch();
