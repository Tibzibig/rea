"""Voix des habitants (Piper). Ignoré si les modèles ne sont pas téléchargés."""
import collections
import os

import pytest

from livingcity.client.voice import VoiceBank, clean_for_speech, estimate_f0
from livingcity.config import SimConfig
from livingcity.sim.world import WorldSim

bank = VoiceBank()
needs_voices = pytest.mark.skipif(not bank.available, reason=f"voix absentes : {bank.error}")


def test_clean_for_speech():
    assert clean_for_speech("Euh… bonjour « toi » (rire)") == "Euh, bonjour toi"


@needs_voices
def test_each_resident_gets_a_stable_voice_matching_gender():
    w = WorldSim(SimConfig(seed=2, population=220))
    voices = {n.id: bank.voice_for(n) for n in w.npcs}
    assert all(v is not None and v.gender == n.gender for n, v in zip(w.npcs, voices.values()))
    distinct = {v for v in voices.values()}            # voix de base + hauteur + débit propres
    assert len(distinct) >= 200, len(distinct)
    assert {(v.model, v.speaker) for v in voices.values()} == {(m, s) for m, s, _ in bank.catalog()}
    assert bank.voice_for(w.npcs[0]) == voices[w.npcs[0].id]          # stable
    rates = collections.Counter(round(v.length_scale, 2) for v in voices.values())
    assert len(rates) > 10                                             # débits variés


@needs_voices
def test_synthesized_speech_is_french_audio_with_expected_pitch(tmp_path):
    w = WorldSim(SimConfig(seed=2, population=120))
    f = next(n for n in w.npcs if n.gender == "f")
    m = next(n for n in w.npcs if n.gender == "m")
    for npc, lo, hi in ((f, 165, 320), (m, 70, 170)):
        v = bank.voice_for(npc)
        path = bank.synth_to_wav("Salut ! Tu connais le café au coin de la rue ?", v, str(tmp_path / f"{npc.id}.wav"))
        assert os.path.getsize(path) > 20000
        audio, sr = bank.synth("Bonjour, je suis content de vous voir.", v)
        assert 1.0 < len(audio) / sr < 6.0
        f0 = estimate_f0(audio, sr)
        assert lo < f0 < hi, (npc.gender, v, f0)
