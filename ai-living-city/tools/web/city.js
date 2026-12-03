// Valmont dans le navigateur : Florian (personnage importé) se promène et parle avec les habitants.
// Dialogues : micro (reconnaissance vocale du navigateur) ou clavier ; réponse à voix haute (synthèse
// vocale du navigateur) ; caméra de conversation ; bulles au-dessus des têtes ; réponses libres par
// Claude si une clé est donnée, sinon moteur local hors ligne. Les habitants se souviennent du joueur.
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import Anthropic from "@anthropic-ai/sdk";
import { RESIDENTS, localReply, normalize } from "./dialogue.js";

const INFO = window.RESIDENT_INFO;
const $ = (id) => document.getElementById(id);
const DEFAULT_MODEL = "claude-opus-5-5";
const TALK_DIST = 3.0;

// ------------------------------------------------------------------ scène
const view = $("view");
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
view.prepend(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb9c7d6);
scene.fog = new THREE.Fog(0xb9c7d6, 45, 150);
const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 400);
camera.position.set(0, 4.2, 8);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 1, 0);
controls.enableDamping = true;
controls.minDistance = 1;
controls.maxDistance = 30;
controls.maxPolarAngle = Math.PI * 0.49;
scene.add(new THREE.HemisphereLight(0xdfe8f5, 0x5a5146, 1.1));
const sun = new THREE.DirectionalLight(0xfff1dc, 2.4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -25, right: 25, top: 25, bottom: -25, near: 1, far: 80 });
sun.shadow.bias = -0.0005;
scene.add(sun, sun.target);

// ------------------------------------------------------------------ ville
const solids = [];
const mat = (c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.9 });
function box(x, y, z, w, h, d, color, solid, parent = scene) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(color));
  m.position.set(x, y + h / 2, z);
  m.castShadow = m.receiveShadow = true;
  parent.add(m);
  if (solid) solids.push({ x0: x - w / 2, x1: x + w / 2, z0: z - d / 2, z1: z + d / 2 });
  return m;
}
function flat(x, z, w, d, y, color) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), mat(color));
  m.rotation.x = -Math.PI / 2;
  m.position.set(x, y, z);
  m.receiveShadow = true;
  scene.add(m);
}
const BLOCK = 24, ROAD = 10, traffic = [];
(function buildCity() {
  flat(0, 0, 400, 400, -0.02, 0x53665b);
  for (let i = -3; i <= 3; i++) {
    flat(i * BLOCK, 0, ROAD, 6 * BLOCK + ROAD, 0, 0x343a40);
    flat(0, i * BLOCK, 6 * BLOCK + ROAD, ROAD, 0.001, 0x343a40);
    for (let k = -36; k <= 36; k += 6) {
      flat(i * BLOCK, k, 0.18, 2.4, 0.004, 0xe8e2c8);
      flat(k, i * BLOCK, 2.4, 0.18, 0.004, 0xe8e2c8);
    }
  }
  const colors = [0xb8a58d, 0xc3c8c4, 0x897d76, 0xd1b795, 0x718078, 0xa86f5c];
  for (let x = -3; x < 3; x++) for (let z = -3; z < 3; z++) {
    const cx = x * BLOCK + BLOCK / 2, cz = z * BLOCK + BLOCK / 2, side = BLOCK - ROAD;
    flat(cx, cz, side, side, 0.01, 0x9a9a94);
    if (x === -1 && z === -1) {                                   // parc
      flat(cx, cz, side - 3, side - 3, 0.02, 0x5f8a4e);
      for (let t = 0; t < 5; t++) {
        const tx = cx - 4 + (t % 3) * 4, tz = cz - 4 + Math.floor(t / 3) * 7;
        box(tx, 0, tz, 0.35, 2.2, 0.35, 0x6b4a2f, true);
        box(tx, 2.2, tz, 2.4, 2.2, 2.4, 0x3f7a3a, false);
      }
      continue;
    }
    const h = 8 + (((x * x * 3 + z * z * 5 + x * z) % 5) + 5) % 5 * 3, bw = side - 4;
    box(cx, 0, cz, bw, h, bw, colors[(((x * 7 + z * 3) % 6) + 6) % 6], true);
    box(cx, h, cz, bw + 0.4, 0.35, bw + 0.4, 0x454b50, false);
    for (let f = 1; f < h / 3; f++) for (let k = -1; k <= 1; k++) {
      box(cx + k * 3.2, f * 3, cz + bw / 2 + 0.03, 1.5, 1.4, 0.06, 0x2f3f52, false);
      box(cx + k * 3.2, f * 3, cz - bw / 2 - 0.03, 1.5, 1.4, 0.06, 0x2f3f52, false);
    }
  }
  const carColors = [0xd65a4a, 0xe3bd58, 0x5282aa, 0xe8e8dc, 0x4f8a5b, 0x7a5ca8];
  for (let i = 0; i < 8; i++) {
    const lane = ((i % 7) - 3) * BLOCK + (i % 2 ? 2.4 : -2.4);
    const car = box(-70 + i * 19, 0, lane, 3.6, 1.2, 1.8, carColors[i % 6], false);
    const top = box(0, 0, 0, 2, 0.6, 1.6, 0x22303c, false, car);
    top.position.set(-0.2, 0.9, 0);
    car.userData = { dir: i % 2 ? 1 : -1, speed: 5 + Math.random() * 4 };
    traffic.push(car);
  }
})();
const blocked = (x, z) => Math.abs(x) > 80 || Math.abs(z) > 80 ||
  solids.some((s) => x > s.x0 - 0.35 && x < s.x1 + 0.35 && z > s.z0 - 0.35 && z < s.z1 + 0.35);

// ------------------------------------------------------------------ Florian (le joueur)
const player = new THREE.Group();
scene.add(player);
let mixer = null, current = null;
const actions = {};
function play(name) {
  const next = actions[name];
  if (!next || next === current) return;
  next.reset().setEffectiveWeight(1).play();
  if (current) current.crossFadeTo(next, 0.3, false);
  current = next;
  for (const b of document.querySelectorAll("#anims button")) b.classList.toggle("on", b.dataset.name === name);
}
function b64ToBuffer(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}
new GLTFLoader().parse(b64ToBuffer($("glb").textContent.trim()), "", (gltf) => {
  gltf.scene.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; o.frustumCulled = false; } });
  player.add(gltf.scene);
  mixer = new THREE.AnimationMixer(gltf.scene);
  for (const clip of gltf.animations) {
    actions[clip.name] = mixer.clipAction(clip);
    const b = document.createElement("button");
    b.textContent = INFO.labels[clip.name] || clip.name;
    b.dataset.name = clip.name;
    b.onclick = () => play(clip.name);
    $("anims").appendChild(b);
  }
  play("idle");
  $("status").textContent = "";
  window.VIEWER_READY = { animations: gltf.animations.length };
}, (err) => { $("status").textContent = "Impossible d'afficher Florian : " + err; window.VIEWER_ERROR = String(err); });

// ------------------------------------------------------------------ habitants
const residents = RESIDENTS.map((d) => {
  const g = new THREE.Group();
  g.position.set(d.path[0][0], 0, d.path[0][1]);
  scene.add(g);
  const part = (w, h, l, x, y, z, c, parent = g) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, l), mat(c));
    m.position.set(x, y, z);
    m.castShadow = true;
    parent.add(m);
    return m;
  };
  const pivot = (x, y, parent = g) => { const p = new THREE.Group(); p.position.set(x, y, 0); parent.add(p); return p; };
  const limb = (x, y, c, w, h) => { const p = pivot(x, y); part(w, h, w, 0, -h / 2, 0, c, p); return p; };
  part(0.48, 0.72, 0.28, 0, 1.12, 0, d.color);
  const head = pivot(0, 1.5);
  part(0.32, 0.36, 0.32, 0, 0.18, 0, d.skin, head);
  part(0.34, 0.12, 0.34, 0, 0.39, 0, d.hair, head);
  part(0.05, 0.05, 0.02, -0.07, 0.22, 0.165, 0x222222, head);           // yeux
  part(0.05, 0.05, 0.02, 0.07, 0.22, 0.165, 0x222222, head);
  const mouth = part(0.12, 0.025, 0.02, 0, 0.09, 0.165, 0x7a3b33, head);
  return { ...d, g, head, mouth, legL: limb(-0.13, 0.8, d.legs, 0.18, 0.78), legR: limb(0.13, 0.8, d.legs, 0.18, 0.78),
    armL: limb(-0.32, 1.46, d.color, 0.15, 0.64), armR: limb(0.32, 1.46, d.color, 0.15, 0.64),
    leg: 0, phase: Math.random() * 6, pause: 0, speaking: false, greetAt: 0 };
});

// ------------------------------------------------------------------ mémoire (gardée dans ce navigateur)
const MEMORY_KEY = "valmont-memoire-v1";
let memory = {};
try { memory = JSON.parse(localStorage.getItem(MEMORY_KEY) || "{}"); } catch { memory = {}; }
const mem = (id) => (memory[id] ||= { met: 0, playerName: "", affinity: 0, facts: [], log: [] });
const saveMemory = () => { try { localStorage.setItem(MEMORY_KEY, JSON.stringify(memory)); } catch { /* navigation privée */ } showMemory(); };
function showMemory() {
  $("memoryView").innerHTML = residents.map((r) => {
    const m = memory[r.id];
    if (!m || !m.met) return `<b>${r.first}</b> : ne vous connaît pas encore.`;
    const mood = m.affinity > 15 ? "vous apprécie" : m.affinity < -10 ? "se méfie de vous" : "vous connaît";
    return `<b>${r.first}</b> ${mood} (${m.met} conversation${m.met > 1 ? "s" : ""})` +
      (m.playerName ? `, sait que vous vous appelez ${m.playerName}` : "") + (m.facts.length ? `. Retient : ${m.facts.slice(-3).join(" ; ")}` : "") + ".";
  }).join("<br>");
}

// ------------------------------------------------------------------ voix
let voices = [];
const loadVoices = () => { voices = (window.speechSynthesis ? speechSynthesis.getVoices() : []).filter((v) => v.lang.toLowerCase().startsWith("fr")); };
if (window.speechSynthesis) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }
const FEMALE = /(amelie|amélie|audrey|aurelie|aurélie|marie|julie|virginie|denise|hortense|celine|céline|lea|léa|female|femme|google français)/i;
function voiceFor(r) {
  if (!voices.length) return null;
  const pool = voices.filter((v) => (r.gender === "f") === FEMALE.test(v.name));
  return (pool.length ? pool : voices)[r.voiceIndex % (pool.length || voices.length)];
}
let speakToken = 0;
function speak(r, text, token) {
  if (!window.speechSynthesis || !text.trim()) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "fr-FR";
  u.pitch = r.pitch;
  u.rate = r.rate;
  const v = voiceFor(r);
  if (v) u.voice = v;
  u.onstart = () => { if (token === speakToken) r.speaking = true; };
  u.onend = u.onerror = () => { if (!speechSynthesis.pending) r.speaking = false; };
  speechSynthesis.speak(u);
}

// ------------------------------------------------------------------ bulles au-dessus des têtes
const bubbles = new Map();          // objet 3D -> {el, until}
function bubble(obj, who, text, seconds, mine = false) {
  let b = bubbles.get(obj);
  if (!b) {
    const el = document.createElement("div");
    el.className = "bubble" + (mine ? " me" : "");
    $("bubbles").appendChild(el);
    b = { el, until: 0 };
    bubbles.set(obj, b);
  }
  b.el.innerHTML = `<b>${who}</b>`;
  b.el.appendChild(document.createTextNode(text));
  b.until = performance.now() + seconds * 1000;
}
const tmp = new THREE.Vector3();
function placeBubbles() {
  const w = view.clientWidth, h = view.clientHeight, now = performance.now();
  for (const [obj, b] of bubbles) {
    obj.getWorldPosition(tmp);
    tmp.y += 2.15;
    const far = tmp.distanceTo(camera.position) > 28;
    tmp.project(camera);
    const visible = now < b.until && tmp.z < 1 && !far;
    b.el.style.opacity = visible ? 1 : 0;
    if (visible) { b.el.style.left = ((tmp.x + 1) / 2) * w + "px"; b.el.style.top = ((1 - tmp.y) / 2) * h + "px"; }
  }
}

// ------------------------------------------------------------------ réponses : Claude ou moteur local
const AI_KEY = "valmont-claude";
let ai = {};
try { ai = JSON.parse(localStorage.getItem(AI_KEY) || "{}"); } catch { ai = {}; }
let client = null;
function setupAI() {
  client = ai.key ? new Anthropic({ apiKey: ai.key, dangerouslyAllowBrowser: true }) : null;
  $("aiState").textContent = client ? `Claude (${ai.model || DEFAULT_MODEL})` : "moteur local (hors ligne)";
  $("model").value = ai.model || DEFAULT_MODEL;
  $("apiKey").value = ai.key ? "••••••••" : "";
}
$("saveKey").onclick = () => {
  const k = $("apiKey").value.trim();
  if (k && !k.startsWith("••")) ai.key = k;
  ai.model = $("model").value.trim() || DEFAULT_MODEL;
  try { localStorage.setItem(AI_KEY, JSON.stringify(ai)); } catch { /* navigation privée : gardée le temps de la visite */ }
  setupAI();
};
$("forgetKey").onclick = () => { ai = {}; try { localStorage.removeItem(AI_KEY); } catch { /* rien */ } setupAI(); };
setupAI();

function hourActivity(r) {
  const h = new Date().getHours();
  return r.day[h < 7 ? 3 : h < 12 ? 0 : h < 18 ? 1 : h < 22 ? 2 : 3];
}
function systemPrompt(r) {
  const m = mem(r.id);
  const known = m.met ? `Vous vous êtes déjà parlé ${m.met} fois.` : "C'est la première fois que vous vous parlez.";
  const past = m.log.slice(-8).map((l) => `${l.who === "me" ? "Lui" : "Toi"} : ${l.text}`).join("\n");
  return `Tu es ${r.name}, ${r.age} ans, ${r.job}, habitant${r.gender === "f" ? "e" : ""} de Valmont, un quartier d'une ville française.
${r.story}
Caractère : ${r.traits}. Façon de parler : ${r.style}.
En ce moment (il est ${new Date().getHours()} h) : ${hourActivity(r)}
Tu parles dans la rue avec un homme de 30 ans en veste noire qui habite le quartier${m.playerName ? `, il s'appelle ${m.playerName}` : " (tu ne connais pas encore son prénom)"}. ${known}
Ton opinion de lui : ${m.affinity > 15 ? "tu l'apprécies" : m.affinity < -10 ? "tu te méfies de lui" : "neutre"}.
${m.facts.length ? "Ce que tu sais de lui : " + m.facts.join(" ; ") + "." : ""}
${past ? "Fin de votre dernière conversation :\n" + past : ""}
Réponds comme à l'oral, dans une vraie conversation : une à trois phrases courtes, en français, sans liste, sans émoji, sans astérisques ni description de gestes. Reste toujours ${r.first} ; ne dis jamais que tu es une IA. Si tu ne sais pas quelque chose, dis-le simplement.`;
}

// ------------------------------------------------------------------ conversation
let conv = null;                    // {r, history, token, savedCam}
const sub = $("subtitle");
function setSubtitle(who, text, thinking = false) {
  sub.innerHTML = "";
  const w = document.createElement("span");
  w.className = "who";
  w.textContent = who + " : ";
  const t = document.createElement("span");
  if (thinking) t.className = "thinking";
  t.textContent = text;
  sub.append(w, t);
}
function nearestResident(max) {
  let best = null, bd = max;
  for (const r of residents) {
    const d = r.g.position.distanceTo(player.position);
    if (d < bd) { bd = d; best = r; }
  }
  return best;
}
function startTalk(r) {
  if (conv) endTalk();
  const d = r.g.position.distanceTo(player.position);
  if (d > TALK_DIST) {                              // depuis la liste : Florian va à sa rencontre
    const dx = player.position.x - r.g.position.x, dz = player.position.z - r.g.position.z, l = Math.hypot(dx, dz) || 1;
    player.position.set(r.g.position.x + (dx / l) * 1.7, 0, r.g.position.z + (dz / l) * 1.7);
    prevPos.copy(player.position);
    controls.target.set(player.position.x, 1, player.position.z);
    camera.position.set(player.position.x, 4.2, player.position.z + 8);
  }
  const m = mem(r.id);
  conv = { r, history: [], token: ++speakToken, savedCam: { pos: camera.position.clone(), target: controls.target.clone() } };
  r.pause = 1e9;
  controls.enabled = false;
  $("dialog").style.display = "block";
  $("hint").style.display = "none";
  $("dialogInfo").textContent = `${r.name}, ${r.age} ans, ${r.job} · réponses : ${client ? "Claude" : "moteur local"} · Échap pour terminer`;
  const opening = localReply(r, m, "", true);
  npcSays(r, opening, conv.token);
  conv.history.push({ role: "assistant", content: opening });
  m.met += 1;
  saveMemory();
  setTimeout(() => $("line").focus(), 50);
}
function endTalk(farewell = true) {           // farewell=false : l'habitant vient déjà de dire au revoir
  if (!conv) return;
  const { r, savedCam } = conv;
  speakToken++;
  if (farewell && window.speechSynthesis) speechSynthesis.cancel();
  if (recognition && listening) recognition.stop();
  r.speaking = false;
  r.pause = 1.5;
  controls.enabled = true;
  camera.position.copy(savedCam.pos);
  controls.target.copy(savedCam.target);
  if (farewell) bubble(r.g, r.first, r.bye[Math.floor(Math.random() * r.bye.length)], 3);
  conv = null;
  $("dialog").style.display = "none";
  $("line").blur();
  play("idle");
}
function npcSays(r, text, token) {
  if (token !== conv?.token) return;
  setSubtitle(r.first, text);
  bubble(r.g, r.first, text, 4 + text.length * 0.06);
  speak(r, text, token);
}
function remember(r, who, text) {
  const m = mem(r.id);
  m.log.push({ who, text: text.slice(0, 220) });
  m.log = m.log.slice(-16);
}
async function playerSays(text) {
  text = text.trim();
  if (!conv || !text) return;
  const { r, token } = conv;
  const m = mem(r.id);
  $("line").value = "";
  bubble(player, "Vous", text, 3 + text.length * 0.05, true);
  play("talk");
  setTimeout(() => { if (conv && current === actions.talk) play("idle"); }, Math.min(4000, 900 + text.length * 55));
  if (window.speechSynthesis) speechSynthesis.cancel();
  remember(r, "me", text);
  // Faits que l'habitant retient (prénom, gentillesse ou insultes), quel que soit le moteur.
  const n = normalize(text);
  const name = text.match(/(?:je m'appelle|je m’appelle|mon (?:pré)?nom (?:c'est|est)|moi c'est|moi c’est)\s+([A-Za-zÀ-ÿ-]{2,20})/i);
  if (name) m.playerName = name[1][0].toUpperCase() + name[1].slice(1);
  if (/\b(merci|sympa|gentil|genial|super|bravo|j'adore|tu es (belle|beau|drole))\b/.test(n)) m.affinity += 5;
  if (/\b(idiot|imbecile|nul|con|conne|deteste|degage|ta gueule|moche|stupide)\b/.test(n)) m.affinity -= 12;
  const fact = text.match(/je (?:suis|travaille|vis|habite|aime|adore|déteste|deteste)\b[^.!?]{3,60}/i);
  if (fact) m.facts = [...m.facts.filter((f) => f !== fact[0]), fact[0]].slice(-6);
  conv.history.push({ role: "user", content: text });
  let reply = "";
  if (client) {
    setSubtitle(r.first, "…", true);
    try {
      let spoken = 0;
      const stream = client.messages.stream({
        model: ai.model || DEFAULT_MODEL,
        max_tokens: 4000,
        system: systemPrompt(r),
        messages: conv.history.slice(-14),
      });
      for await (const ev of stream) {
        if (token !== conv?.token) return;                         // conversation terminée entre-temps
        if (ev.type === "content_block_delta" && ev.delta.type === "text_delta") {
          reply += ev.delta.text;
          setSubtitle(r.first, reply);
          bubble(r.g, r.first, reply, 6 + reply.length * 0.06);
          // On dit chaque phrase dès qu'elle est complète : la voix démarre sans attendre la fin.
          const done = reply.slice(spoken).match(/^[\s\S]*?[.!?…](?=\s|$)/);
          if (done && /\s$/.test(reply)) { speak(r, done[0], token); spoken += done[0].length; }
        }
      }
      if (reply.slice(spoken).trim()) speak(r, reply.slice(spoken), token);
    } catch (e) {
      const why = e instanceof Anthropic.AuthenticationError ? "clé API refusée"
        : e instanceof Anthropic.RateLimitError ? "trop de demandes, réessayez dans un instant"
        : e instanceof Anthropic.APIError ? `erreur ${e.status}` : "pas de connexion";
      $("dialogInfo").textContent = `Claude indisponible (${why}) : réponse du moteur local.`;
      reply = "";
    }
  }
  if (!reply.trim()) {
    reply = localReply(r, m, text, false);
    npcSays(r, reply, token);
  }
  if (token !== conv?.token) return;
  conv.history.push({ role: "assistant", content: reply.trim() });
  remember(r, "npc", reply.trim());
  saveMemory();
  if (/\b(au revoir|bonne (journee|soiree)|a plus|a bientot|salut a plus)\b/.test(n)) setTimeout(() => { if (conv?.token === token) endTalk(false); }, 2500);
}
$("send").onclick = () => playerSays($("line").value);
$("bye").onclick = () => endTalk();
$("line").addEventListener("keydown", (e) => {
  if (e.key === "Enter") playerSays($("line").value);
  if (e.key === "Escape") endTalk();
  e.stopPropagation();
});

// ------------------------------------------------------------------ micro (reconnaissance vocale du navigateur)
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null, listening = false;
if (SR) {
  recognition = new SR();
  recognition.lang = "fr-FR";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.onresult = (e) => {
    let text = "";
    for (const res of e.results) text += res[0].transcript;
    $("line").value = text;
    if (e.results[e.results.length - 1].isFinal) playerSays(text);
  };
  recognition.onend = () => { listening = false; $("mic").classList.remove("listening"); $("mic").textContent = "🎤 Parler"; };
  recognition.onerror = (e) => {
    $("dialogInfo").textContent = e.error === "not-allowed" ? "Micro refusé : autorisez-le dans la barre d'adresse, ou écrivez votre phrase."
      : e.error === "network" ? "La dictée a besoin d'Internet dans ce navigateur. Vous pouvez écrire votre phrase."
      : e.error === "no-speech" ? "Je n'ai rien entendu. Réessayez, ou écrivez votre phrase." : "Micro indisponible : écrivez votre phrase.";
  };
  $("mic").onclick = () => {
    if (listening) { recognition.stop(); return; }
    if (window.speechSynthesis) speechSynthesis.cancel();      // on coupe l'habitant pour l'écouter
    try { recognition.start(); listening = true; $("mic").classList.add("listening"); $("mic").textContent = "● J'écoute…"; } catch { /* déjà lancé */ }
  };
} else {
  $("mic").disabled = true;
  $("mic").title = "Ce navigateur ne sait pas écouter le micro. Utilisez Chrome ou Edge, ou écrivez votre phrase.";
}

// ------------------------------------------------------------------ liste des habitants
for (const r of residents) {
  const b = document.createElement("button");
  b.innerHTML = `<b>${r.name}</b><br><small>${r.age} ans, ${r.job}</small>`;
  b.onclick = () => startTalk(r);
  $("residentList").appendChild(b);
}
showMemory();
$("forget").onclick = () => {
  if (!confirm("Les habitants vont oublier toutes vos conversations. Continuer ?")) return;
  memory = {};
  try { localStorage.removeItem(MEMORY_KEY); } catch { /* rien */ }
  showMemory();
};
$("title").textContent = INFO.name;
$("sub").textContent = INFO.subtitle;
$("limits").textContent = INFO.limits;

// ------------------------------------------------------------------ immeubles importés (.glb)
$("importModels").onclick = () => $("modelFiles").click();
$("modelFiles").onchange = (e) => Array.from(e.target.files).slice(0, 2).forEach((f, i) => f.arrayBuffer().then((buf) =>
  new GLTFLoader().parse(buf, "", (g) => {
    let size = 0;
    g.scene.traverse((o) => {
      if (o.isMesh && o.geometry) {
        o.geometry.computeBoundingBox();
        const b = o.geometry.boundingBox;
        size = Math.max(size, b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z);
        o.castShadow = o.receiveShadow = true;
      }
    });
    g.scene.scale.setScalar(size ? Math.min(1, 22 / size) : 1);
    g.scene.position.set(player.position.x + (i ? 8 : -8), 0, player.position.z - 8);
    scene.add(g.scene);
  }, () => { $("status").textContent = `Impossible de lire ${f.name} (seuls les fichiers .glb sont acceptés).`; })));

// ------------------------------------------------------------------ clavier
const keys = {};
window.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT") return;
  keys[e.code] = true;
  if (e.code === "KeyE" && !conv) { const r = nearestResident(TALK_DIST); if (r) startTalk(r); }
  if (e.code === "Escape") endTalk();
  if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"].includes(e.code)) e.preventDefault();
});
window.addEventListener("keyup", (e) => { keys[e.code] = false; });
window.addEventListener("blur", () => { for (const k in keys) keys[k] = false; });

// ------------------------------------------------------------------ boucle
function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
resize();
const clock = new THREE.Clock();
const prevPos = player.position.clone();
const angleTo = (from, to) => ((to - from + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
const look = (obj, x, z, k) => { obj.rotation.y += angleTo(obj.rotation.y, Math.atan2(x - obj.position.x, z - obj.position.z)) * k; };

renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.05), t = clock.elapsedTime;
  const forward = (keys.KeyW || keys.ArrowUp ? 1 : 0) - (keys.KeyS || keys.ArrowDown ? 1 : 0);
  const side = (keys.KeyD || keys.ArrowRight ? 1 : 0) - (keys.KeyA || keys.ArrowLeft ? 1 : 0);
  const running = keys.ShiftLeft || keys.ShiftRight;
  if ((forward || side) && conv) endTalk();                       // partir met fin à la conversation
  if (forward || side) {
    let fx = controls.target.x - camera.position.x, fz = controls.target.z - camera.position.z;
    const fl = Math.hypot(fx, fz) || 1;
    fx /= fl; fz /= fl;
    let dx = fx * forward - fz * side, dz = fz * forward + fx * side;
    const l = Math.hypot(dx, dz) || 1, step = (running ? 6.2 : 1.6) * dt;
    dx /= l; dz /= l;
    if (!blocked(player.position.x + dx * step, player.position.z)) player.position.x += dx * step;
    if (!blocked(player.position.x, player.position.z + dz * step)) player.position.z += dz * step;
    player.rotation.y += angleTo(player.rotation.y, Math.atan2(dx, dz)) * Math.min(1, dt * 10);
    play(running ? "run" : "walk");
  } else if (current === actions.walk || current === actions.run) play("idle");
  if (mixer) mixer.update(dt);

  for (const r of residents) {
    const talking = conv?.r === r;
    if (talking) {                                                // il regarde Florian, gestes en parlant
      look(r.g, player.position.x, player.position.z, Math.min(1, dt * 6));
      look(player, r.g.position.x, r.g.position.z, Math.min(1, dt * 6));
      const s = r.speaking ? 1 : 0;
      r.armR.rotation.x = s * (-0.5 + Math.sin(t * 3.1) * 0.35);
      r.armR.rotation.z = s * 0.25;
      r.armL.rotation.x = s * (-0.25 + Math.sin(t * 2.3 + 1) * 0.2);
      r.head.rotation.x = s * Math.sin(t * 5) * 0.06 - 0.04;
      r.mouth.scale.y = r.speaking ? 1 + Math.abs(Math.sin(t * 14)) * 2.5 : 1;
      r.legL.rotation.x = r.legR.rotation.x = 0;
      continue;
    }
    r.mouth.scale.y = 1;
    r.armR.rotation.z = 0;
    r.head.rotation.x = 0;
    if (r.pause > 0) {
      r.pause -= dt;
      r.legL.rotation.x = r.legR.rotation.x = r.armL.rotation.x = r.armR.rotation.x = 0;
      continue;
    }
    const target = r.path[1 - r.leg], dx = target[0] - r.g.position.x, dz = target[1] - r.g.position.z, d = Math.hypot(dx, dz);
    if (d < 0.1) { r.leg = 1 - r.leg; r.pause = 2 + Math.random() * 3; continue; }
    const s = Math.min(d, 1.3 * dt);
    r.g.position.x += (dx / d) * s;
    r.g.position.z += (dz / d) * s;
    r.g.rotation.y = Math.atan2(dx, dz);
    r.phase += dt * 6;
    const w = Math.sin(r.phase) * 0.45;
    r.legL.rotation.x = w; r.legR.rotation.x = -w; r.armL.rotation.x = -w * 0.8; r.armR.rotation.x = w * 0.8;
    // Un habitant qui croise Florian le salue de temps en temps.
    if (!conv && r.g.position.distanceTo(player.position) < 4 && t > r.greetAt) {
      const m = mem(r.id);
      bubble(r.g, r.first, m.playerName ? `Salut ${m.playerName} !` : r.hello, 3);
      r.greetAt = t + 25;
    }
  }
  const near = !conv && nearestResident(TALK_DIST);
  $("hint").style.display = near ? "block" : "none";
  if (near) $("hint").textContent = `E : parler à ${near.first}`;
  for (const c of traffic) {
    c.position.x += c.userData.dir * c.userData.speed * dt;
    if (c.position.x > 80) c.position.x = -80;
    if (c.position.x < -80) c.position.x = 80;
    c.rotation.y = c.userData.dir > 0 ? 0 : Math.PI;
  }
  if (conv) {                                                     // caméra de conversation : par-dessus l'épaule
    const r = conv.r, px = player.position.x, pz = player.position.z;
    let dx = r.g.position.x - px, dz = r.g.position.z - pz;
    const l = Math.hypot(dx, dz) || 1;
    dx /= l; dz /= l;
    const want = new THREE.Vector3(px - dx * 1.5 - dz * 0.75, 1.85, pz - dz * 1.5 + dx * 0.75);
    camera.position.lerp(want, Math.min(1, dt * 3));
    controls.target.lerp(new THREE.Vector3(r.g.position.x, 1.45, r.g.position.z), Math.min(1, dt * 3));
    camera.lookAt(controls.target);
  } else {
    const d = player.position.clone().sub(prevPos);              // la caméra suit sans perdre l'angle choisi
    camera.position.add(d);
    controls.target.add(d);
    controls.update();
  }
  prevPos.copy(player.position);
  sun.position.set(player.position.x + 12, 24, player.position.z + 16);
  sun.target.position.copy(player.position);
  renderer.render(scene, camera);
  placeBubbles();
});
window.CITY_READY = true;
window.VALMONT = { residents, player, startTalk, endTalk, playerSays, get conv() { return conv; }, memory: () => memory };
