import math
import time

from livingcity.ai.dialogue import DialogueManager
from livingcity.ai.offline import OfflineEngine, detect
from livingcity.config import AIConfig, SimConfig
from livingcity.sim.memory import Memory
from livingcity.sim.world import WorldSim


def make_world(pop=120, seed=21):
    w = WorldSim(SimConfig(seed=seed, population=pop))
    p = w.add_player("Alex")
    for _ in range(200):
        w.update(0.1)
    return w, p


def street_npc(w, p):
    cands = [n for n in w.npcs if not n.inside and n.activity != "sleep"]
    npc = min(cands, key=lambda n: math.dist(n.pos, p.pos))
    p.pos = (npc.pos[0] + 1.0, npc.pos[1])
    w._recompute_tiers()
    return npc


def talk(dm, w, npc, p, text):
    assert dm.say(npc, p, text)
    for _ in range(200):
        res = dm.poll()
        if res:
            return res[0].data
        time.sleep(0.01)
    raise AssertionError("pas de réponse")


def test_intent_detection():
    kinds = lambda t: [k for k, _ in detect(t)]
    assert "tell_name" in kinds("Salut, je m'appelle Karim")
    assert "directions" in kinds("Où est la clinique ?")
    assert "insult" in kinds("t'es vraiment un idiot")
    assert "bye" in kinds("Bon, à plus !")
    assert "job" in kinds("Tu fais quoi dans la vie ?")


def test_conversation_effects_and_memory():
    w, p = make_world()
    dm = DialogueManager(w, AIConfig(provider="offline"))
    npc = street_npc(w, p)
    assert w.command(p.id, "start_talk", npc_id=npc.id)
    dm.open(npc, p)
    r = talk(dm, w, npc, p, "Bonjour, je m'appelle Alex")
    assert "Alex" in r["reply"]
    assert w.known_name(npc, p) == "Alex"
    r = talk(dm, w, npc, p, "Où se trouve la supérette ?")
    assert r["action"] == "give_directions"
    assert p.waypoint is not None
    talk(dm, w, npc, p, "Merci, tu es super sympa")
    dm.close(npc, p)
    rel = w.relations.get(npc.id, p.id)
    assert rel.affinity > 0
    assert any(m.kind == "talk" for m in npc.memory.about(p.id))
    # À la rencontre suivante, le PNJ reconnaît le joueur et le salue par son prénom.
    npc.talking_to = None
    greet = OfflineEngine(seed=1).greeting(w, npc, p)
    assert "Alex" in greet or "revoir" in greet or "vus" in greet


def test_insults_damage_relationship():
    w, p = make_world(seed=22)
    dm = DialogueManager(w, AIConfig(provider="offline"))
    npc = street_npc(w, p)
    w.command(p.id, "start_talk", npc_id=npc.id)
    dm.open(npc, p)
    r = talk(dm, w, npc, p, "T'es qu'un idiot, imbécile")
    assert r["affinity_change"] < 0
    assert r["action"] in ("end_conversation", "call_police")
    assert w.relations.get(npc.id, p.id).affinity < 0


def test_replies_not_repetitive():
    w, p = make_world(seed=23)
    dm = DialogueManager(w, AIConfig(provider="offline"))
    npc = street_npc(w, p)
    w.command(p.id, "start_talk", npc_id=npc.id)
    dm.open(npc, p)
    replies = {talk(dm, w, npc, p, "Ça va ?")["reply"] for _ in range(4)}
    assert len(replies) >= 3


def test_crime_witnesses_police_and_gossip():
    w, p = make_world(pop=200, seed=24)
    victim = street_npc(w, p)
    # Placer des témoins autour.
    others = [n for n in w.npcs if n is not victim and not n.inside and n.activity != "sleep"][:6]
    for i, n in enumerate(others):
        n.pos = (victim.pos[0] + 3 + i, victim.pos[1])
        n.path = []
    w._recompute_tiers()
    for _ in range(3):
        w.command(p.id, "hit")
        victim.fleeing_until = 0
        p.pos = (victim.pos[0] + 1.0, victim.pos[1])
    assert any(m.kind == "crime" for m in victim.memory.about(p.id))
    assert w.relations.get(victim.id, p.id).affinity < -50
    assert p.wanted > 0
    assert any(n.chase == p.id for n in w.npcs)
    # Les ragots se propagent : quelqu'un qui n'a rien vu finit par l'apprendre.
    witnesses = {n.id for n in w.npcs if any(m.kind == "crime" and m.about == p.id for m in n.memory.episodes)}
    listener = next(n for n in w.npcs if n.id not in witnesses and n is not victim)
    w._meet(victim, listener)
    assert any(m.kind == "gossip" and m.about == p.id for m in listener.memory.episodes)
    assert w.relations.get(listener.id, p.id).affinity < 0
    # La police finit par arrêter le joueur s'il ne bouge pas.
    for _ in range(4000):
        w.update(0.05)
        if p.wanted == 0:
            break
    assert p.wanted == 0
    assert p.arrests == 1 or any(e for e in w.drain_events())


def test_delivery_mission_pays_and_is_remembered():
    w, p = make_world(seed=25)
    depot = w.city.by_kind["depot"][0]
    w.clock.minutes = 10 * 60
    msg = w.command(p.id, "building_action", building_id=depot.id, action="take_mission")
    assert "Livraison" in msg
    m = p.mission
    money = p.money
    p.pos = w.city.buildings[m["dest"]].door
    w.update(0.1)
    assert p.money == money + m["reward"]
    if m["recipient"]:
        rec = w.by_id[m["recipient"]]
        assert any(x.kind == "helped" for x in rec.memory.about(p.id))


def test_claude_profile_contains_context():
    from livingcity.ai.claude_engine import SCHEMA, build_profile
    w, p = make_world(seed=26)
    npc = street_npc(w, p)
    npc.memory.add(Memory(w.clock.minutes, "helped", p.id, "Cette personne m'a aidé à porter mes courses.", 6, 0.6))
    prof = build_profile(w, npc, p, "Tu te souviens de moi ?")
    assert npc.name in prof and "porter mes courses" in prof and "LIEUX DU QUARTIER" in prof
    assert set(SCHEMA["required"]) == set(SCHEMA["properties"])


def test_claude_request_against_local_mock(monkeypatch):
    """Vérifie la requête envoyée à l'API (sans réseau ni clé réelle) et l'application des effets."""
    import http.server
    import json
    import threading

    import pytest
    pytest.importorskip("anthropic")
    from livingcity.ai import claude_engine
    seen = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen["body"] = json.loads(self.rfile.read(int(self.headers["content-length"])))
            text = json.dumps({"reply": "Enchantée Alex !", "emotion": "joyeux", "affinity_change": 4,
                               "remember": "Alex s'est présenté poliment.", "learned_player_name": "Alex",
                               "action": "none", "place": ""})
            data = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": seen["body"]["model"],
                               "stop_reason": "end_turn", "stop_sequence": None,
                               "content": [{"type": "text", "text": text}],
                               "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-dummy")
    w, p = make_world(seed=27)
    dm = DialogueManager(w, AIConfig(provider="claude"))
    assert dm.claude is not None
    npc = street_npc(w, p)
    w.command(p.id, "start_talk", npc_id=npc.id)
    dm.open(npc, p)
    r = talk(dm, w, npc, p, "Bonjour, moi c'est Alex")
    srv.shutdown()
    assert r["reply"] == "Enchantée Alex !"
    body = seen["body"]
    assert body["model"] == "claude-opus-5-5" and body["fallbacks"] == "default"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert npc.name in body["system"][1]["text"]
    assert w.known_name(npc, p) == "Alex"
    assert any("poliment" in m.text for m in npc.memory.about(p.id))


# ---------------------------------------------------------------- V2 : personnalités et conversations entre habitants
def test_profiles_are_unique_and_shape_speech():
    import random as _r

    from livingcity.ai import persona
    from livingcity.config import SimConfig
    from livingcity.sim.world import WorldSim
    w = WorldSim(SimConfig(seed=3, population=200))
    profiles = {(n.profile["backstory"], n.profile["speech_style"], n.profile["likes"], n.profile["secret"]) for n in w.npcs}
    assert len(profiles) >= 190, "chaque habitant doit avoir une personnalité (quasi) unique"
    styles = {n.profile["speech_style"] for n in w.npcs}
    assert len(styles) == 8
    voices = {n.profile["voice_seed"] for n in w.npcs}
    assert len(voices) > 190
    argot = next(n for n in w.npcs if n.profile["speech_style"] == "argot")
    sec = next(n for n in w.npcs if n.profile["speech_style"] == "sec")
    rng = _r.Random(1)
    assert "Wesh" in persona.stylize(argot, "Bonjour, je ne sais pas.", rng, 0)
    assert persona.stylize(sec, "Bien sûr. Je travaille au café. C'est sympa.", rng, 0).count(".") == 2


def test_offline_answers_use_profile_and_emotion():
    from livingcity.ai.offline import OfflineEngine
    from livingcity.config import SimConfig
    from livingcity.sim.world import WorldSim
    w = WorldSim(SimConfig(seed=4, population=120))
    p = w.add_player("Alex")
    npc = w.npcs[5]
    eng = OfflineEngine(seed=1)
    r = eng.reply(w, npc, p, "D'où tu viens ?", [])
    assert npc.profile["origin"] in r["reply"] or npc.profile["origin"].split()[-1] in r["reply"]
    r = eng.reply(w, npc, p, "Tu aimes quoi comme plat ?", [])
    assert npc.profile["likes"].lower() in r["reply"].lower()
    npc.feel("triste", 0.9, w.clock.minutes, 120)
    r = eng.reply(w, npc, p, "Tu as l'air triste", [])
    assert "triste" in r["reply"]


def test_local_npc_exchange_is_coherent():
    import random as _r

    from livingcity.ai.npc_talk import ConversationDirector, first_person, local_exchange
    from livingcity.config import SimConfig
    from livingcity.sim.world import WorldSim
    assert first_person("se plaint du bruit des voitures") == "je me plains du bruit des voitures"
    assert first_person("adore l'ambiance du quartier") == "j'adore l'ambiance du quartier"
    w = WorldSim(SimConfig(seed=8, population=150, start_hour=10))
    p = w.add_player("Alex")
    rng = _r.Random(2)
    a, b = w.npcs[10], w.npcs[11]
    for _ in range(30):
        res = local_exchange(w, a, b, rng)
        assert 2 <= len(res["lines"]) <= 6
        speakers = [s for s, _ in res["lines"]]
        assert set(speakers) <= {a.id, b.id} and speakers[0] == a.id
        assert all(t and "{" not in t for _, t in res["lines"])
    # Hostiles : échange glacial et effet négatif.
    w.relations.adjust(a.id, b.id, affinity=-80, familiarity=30)
    w.relations.adjust(b.id, a.id, affinity=-80, familiarity=30)
    assert local_exchange(w, a, b, rng)["effect"] < 0
    # Le directeur déclenche de vraies conversations près du joueur, au parc.
    for i, n in enumerate(w.npcs[20:40]):
        w._unseat(n)
        n.inside, n.path = None, []
        n.pos = (w.park.door[0] + (i % 5) * 1.2, w.park.door[1] + 3 + (i // 5) * 1.2)
        n.activity, n.until = "stroll", w.clock.minutes + 300
        n.wander_until = 1e9
    p.pos = w.park.door
    w._recompute_tiers()
    director = ConversationDirector(w, None, seed=1, interval=1.0)
    talks = []
    for _ in range(400):
        w.update(0.25)
        director.tick(0.25)
        talks += [e for e in w.drain_events() if e.kind == "npc_talk"]
    assert director.stats["local"] >= 3 and len(talks) >= 6
    assert any(m.kind == "talk" and m.about.startswith("npc:") for n in w.npcs[20:40] for m in n.memory.episodes)


def test_claude_npc_exchange_against_fake_server():
    """Requête réelle du SDK vers un faux serveur local : vérifie le format envoyé et le décodage."""
    import json as _json
    import threading as _th
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from livingcity.ai import claude_engine
    from livingcity.config import SimConfig
    from livingcity.sim.world import WorldSim
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = _json.loads(self.rfile.read(int(self.headers["content-length"])))
            seen["body"] = body
            out = {"topic": "le marché", "tone": "amical",
                   "lines": [{"speaker": "A", "text": "Tu es allé au marché ?"}, {"speaker": "B", "text": "Oui, ce matin !"}]}
            msg = {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"], "stop_reason": "end_turn",
                   "content": [{"type": "text", "text": _json.dumps(out)}], "usage": {"input_tokens": 10, "output_tokens": 10}}
            data = _json.dumps(msg).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    _th.Thread(target=srv.serve_forever, daemon=True).start()
    import anthropic
    eng = claude_engine.ClaudeEngine.__new__(claude_engine.ClaudeEngine)
    eng.client = anthropic.Anthropic(api_key="test", base_url=f"http://127.0.0.1:{srv.server_port}")
    eng.model, eng.effort, eng.max_tokens = "claude-opus-5-5", "low", 600
    w = WorldSim(SimConfig(seed=9, population=60))
    a, b = w.npcs[0], w.npcs[1]
    res = claude_engine.npc_exchange(eng, w, a, b)
    srv.shutdown()
    assert res["lines"] == [(a.id, "Tu es allé au marché ?"), (b.id, "Oui, ce matin !")]
    assert res["effect"] == 1.0 and res["topic"] == "le marché"
    body = seen["body"]
    assert body["output_config"]["format"]["schema"]["required"] == ["topic", "tone", "lines"]
    assert a.profile["speech_desc"] in body["messages"][0]["content"]
