// Visionneuse d'un habitant : modèle et animations intégrés à la page (aucun fichier externe).
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const INFO = window.RESIDENT_INFO;
const ORDER = ["idle", "wait", "walk", "run", "turn_left", "turn_right", "talk", "wave", "phone",
  "argue", "work", "hit", "sit", "sit_talk", "lie", "injured"];
const SITTING = new Set(["sit", "sit_talk"]);

const view = document.getElementById("view");
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
view.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb9c7d6);
scene.fog = new THREE.Fog(0xb9c7d6, 12, 30);
const camera = new THREE.PerspectiveCamera(35, 1, 0.05, 100);
camera.position.set(1.6, 1.5, 3.6);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0.95, 0);
controls.enableDamping = true;
controls.minDistance = 0.5;
controls.maxDistance = 10;
controls.maxPolarAngle = Math.PI * 0.495;

scene.add(new THREE.HemisphereLight(0xdfe8f5, 0x5a5146, 1.1));
const sun = new THREE.DirectionalLight(0xfff1dc, 2.4);
sun.position.set(3, 6, 4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -3, right: 3, top: 3, bottom: -3, near: 0.5, far: 20 });
sun.shadow.bias = -0.0005;
scene.add(sun);
const fill = new THREE.DirectionalLight(0xcfdcff, 0.6);
fill.position.set(-4, 3, -2);
scene.add(fill);

const ground = new THREE.Mesh(new THREE.CircleGeometry(14, 64), new THREE.MeshStandardMaterial({ color: 0x8b8f86, roughness: 1 }));
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);
const grid = new THREE.GridHelper(8, 16, 0x6f736b, 0x7c8078);
grid.position.y = 0.002;
scene.add(grid);

// Banc (pour les animations assises) : assise à 45 cm, comme les bancs du parc du jeu.
const bench = new THREE.Group();
const wood = new THREE.MeshStandardMaterial({ color: 0x8a5a33, roughness: 0.8 });
const seat = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.06, 0.45), wood);
seat.position.set(0, 0.42, 0.12);
const back = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.45, 0.05), wood);
back.position.set(0, 0.72, 0.36);
for (const m of [seat, back]) { m.castShadow = m.receiveShadow = true; bench.add(m); }
for (const x of [-0.7, 0.7]) {
  const leg = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.42, 0.4), new THREE.MeshStandardMaterial({ color: 0x3a3a3a }));
  leg.position.set(x, 0.21, 0.12);
  leg.castShadow = true;
  bench.add(leg);
}
bench.rotation.y = Math.PI;
bench.visible = false;
scene.add(bench);

let mixer = null, current = null, actions = {}, model = null;
const clock = new THREE.Clock();
const status = document.getElementById("status");

function play(name) {
  const next = actions[name];
  if (!next || next === current) return;
  next.reset().setEffectiveWeight(1).play();
  if (current) current.crossFadeTo(next, 0.3, false);
  current = next;
  bench.visible = SITTING.has(name);
  for (const b of document.querySelectorAll("#anims button")) b.classList.toggle("on", b.dataset.name === name);
}

function b64ToBuffer(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}

new GLTFLoader().parse(b64ToBuffer(document.getElementById("glb").textContent.trim()), "", (gltf) => {
  model = gltf.scene;
  model.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = o.receiveShadow = true;
      o.frustumCulled = false;            // le corps bouge : pas d'élimination par la caméra
    }
  });
  scene.add(model);
  mixer = new THREE.AnimationMixer(model);
  const box = document.getElementById("anims");
  const names = ORDER.filter((n) => gltf.animations.some((a) => a.name === n))
    .concat(gltf.animations.map((a) => a.name).filter((n) => !ORDER.includes(n)));
  for (const n of names) {
    actions[n] = mixer.clipAction(gltf.animations.find((a) => a.name === n));
    const btn = document.createElement("button");
    btn.textContent = INFO.labels[n] || n;
    btn.dataset.name = n;
    btn.onclick = () => play(n);
    box.appendChild(btn);
  }
  play("idle");
  status.textContent = "";
  window.VIEWER_READY = { animations: names.length, joints: gltf.parser.json.nodes.length - 1 };
}, (err) => {
  status.textContent = "Impossible d'afficher le personnage : " + err;
  window.VIEWER_ERROR = String(err);
});

document.getElementById("speed").oninput = (e) => {
  document.getElementById("speedv").textContent = Number(e.target.value).toFixed(1) + "×";
};
document.getElementById("spin").onchange = (e) => { controls.autoRotate = e.target.checked; };
document.getElementById("face").onclick = () => {
  controls.target.set(0, 1.62, 0);
  camera.position.set(0.25, 1.68, 0.9);
};
document.getElementById("full").onclick = () => {
  controls.target.set(0, 0.95, 0);
  camera.position.set(1.6, 1.5, 3.6);
};

function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
resize();

renderer.setAnimationLoop(() => {
  const dt = clock.getDelta();
  if (mixer) mixer.update(dt * Number(document.getElementById("speed").value));
  controls.update();
  renderer.render(scene, camera);
});
