"""Voix des habitants : synthèse vocale française locale (Piper), audio 3D.

- Chaque habitant reçoit une voix stable : une voix de base de son genre
  (2 féminines, 2 masculines), qu'il module avec sa propre hauteur et son
  propre débit (tirés de son profil). Le modèle multi-locuteurs « mls » a été
  écarté : la plupart de ses locuteurs divaguent (4 à 19 s pour une phrase de 2 s).
- La synthèse tourne dans un thread : le jeu ne se fige jamais. Les fichiers
  WAV produits sont mis en cache (même phrase + même voix = même fichier).
- Sans modèles (voir tools/download_voices.py) ou sans Piper, le jeu reste
  muet mais fonctionne normalement.
"""
from __future__ import annotations

import glob
import hashlib
import os
import queue
import re
import threading
import wave
from dataclasses import dataclass

import numpy as np

# Genre connu des voix à un seul locuteur (ou par identifiant de locuteur).
KNOWN = {
    ("fr_FR-siwis-medium", 0): "f",
    ("fr_FR-tom-medium", 0): "m",
    ("fr_FR-upmc-medium", 0): "f",     # jessica
    ("fr_FR-upmc-medium", 1): "m",     # pierre
}


def default_voices_dir() -> str:
    env = os.environ.get("LIVINGCITY_VOICES")
    if env:
        return env
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "voices"))


@dataclass(frozen=True)
class Voice:
    model: str
    speaker: int
    gender: str
    length_scale: float     # > 1 : plus lent
    play_rate: float        # hauteur (appliquée à la lecture)


def clean_for_speech(text: str) -> str:
    t = text.replace("…", ", ").replace("«", "").replace("»", "").replace("—", ", ")
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip(" ,")
    return t


def estimate_f0(audio: np.ndarray, sr: int) -> float:
    """Hauteur fondamentale médiane (Hz) par autocorrélation sur des trames voisées."""
    x = audio.astype(np.float32)
    x /= (np.abs(x).max() or 1.0)
    frame = int(sr * 0.04)
    lo, hi = int(sr / 320), int(sr / 70)
    f0s = []
    for start in range(0, len(x) - frame, frame // 2):
        seg = x[start:start + frame]
        if np.sqrt(np.mean(seg ** 2)) < 0.08:
            continue
        seg = seg - seg.mean()
        ac = np.correlate(seg, seg, mode="full")[frame - 1:]
        if ac[0] <= 0:
            continue
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] / ac[0] > 0.45:
            f0s.append(sr / lag)
    return float(np.median(f0s)) if f0s else 0.0


class VoiceBank:
    """Modèles Piper disponibles et attribution d'une voix à chaque habitant."""

    def __init__(self, voices_dir: str | None = None):
        self.dir = voices_dir or default_voices_dir()
        self.models = {os.path.basename(p)[:-5]: p for p in sorted(glob.glob(os.path.join(self.dir, "*.onnx")))}
        self._loaded: dict[str, object] = {}
        self._lock = threading.Lock()
        self.error = ""
        try:
            import piper  # noqa: F401
        except Exception as exc:     # paquet optionnel
            self.models = {}
            self.error = f"piper indisponible ({type(exc).__name__})"
        if not self.models and not self.error:
            self.error = f"aucune voix dans {self.dir} (lancez tools/download_voices.py)"

    @property
    def available(self) -> bool:
        return bool(self.models)

    def load(self, model: str):
        with self._lock:
            v = self._loaded.get(model)
            if v is None:
                from piper import PiperVoice
                v = PiperVoice.load(self.models[model])
                self._loaded[model] = v
            return v

    def sample_rate(self, model: str) -> int:
        return self.load(model).config.sample_rate

    def synth(self, text: str, voice: Voice) -> tuple[np.ndarray, int]:
        from piper.config import SynthesisConfig
        pv = self.load(voice.model)
        cfg = SynthesisConfig(speaker_id=voice.speaker if pv.config.num_speakers > 1 else None,
                              length_scale=voice.length_scale, noise_scale=0.6, noise_w_scale=0.75)
        chunks = [c.audio_int16_array for c in pv.synthesize(clean_for_speech(text), syn_config=cfg)]
        audio = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.int16)
        return audio, pv.config.sample_rate

    def synth_to_wav(self, text: str, voice: Voice, path: str) -> str:
        audio, sr = self.synth(text, voice)
        tmp = path + ".part"
        with wave.open(tmp, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(audio.astype(np.int16).tobytes())
        os.replace(tmp, path)
        return path

    def catalog(self) -> list[tuple[str, int, str]]:
        """(modèle, locuteur, genre) pour toutes les voix installées."""
        return [(m, spk, g) for (m, spk), g in KNOWN.items() if m in self.models]

    def voice_for(self, npc) -> Voice | None:
        cat = [c for c in self.catalog() if c[2] == npc.gender] or self.catalog()
        if not cat:
            return None
        prof = npc.profile or {}
        seed = prof.get("voice_seed", hash(npc.id) & 0xFFFF)
        model, spk, g = cat[seed % len(cat)]
        rate = prof.get("voice_rate", 1.0)
        pitch = prof.get("voice_pitch", 1.0)
        # La hauteur est appliquée en accélérant la lecture : on ralentit d'autant la synthèse
        # pour que le débit final soit bien `rate`.
        return Voice(model, spk, g, length_scale=round(pitch / rate, 3), play_rate=pitch)


class VoicePlayer:
    """Fait parler les habitants en 3D dans Panda3D (thread de synthèse + cache WAV)."""

    def __init__(self, base, bank: VoiceBank, cache_dir: str, max_pending: int = 3):
        self.base = base
        self.bank = bank
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.max_pending = max_pending
        self._jobs: queue.Queue = queue.Queue()
        self._done: queue.Queue = queue.Queue()
        self._pending = 0
        self.playing: dict[str, object] = {}
        self.stats = {"spoken": 0, "synth": 0, "cached": 0, "errors": 0, "dropped": 0}
        self.audio3d = None
        mgrs = getattr(base, "sfxManagerList", None) or []
        if mgrs and mgrs[0].isValid():
            from direct.showbase.Audio3DManager import Audio3DManager
            self.audio3d = Audio3DManager(mgrs[0], base.camera)
            self.audio3d.setDistanceFactor(1.0)
            self.audio3d.setDropOffFactor(0.6)
        self.enabled = bank.available
        if self.enabled:
            threading.Thread(target=self._worker, daemon=True).start()

    @property
    def status(self) -> str:
        if not self.enabled:
            return "Voix : désactivées (" + (self.bank.error or "?") + ")"
        return f"Voix : {len(self.bank.catalog())} voix françaises" + ("" if self.audio3d else " (pas de sortie audio)")

    def path_for(self, text: str, voice: Voice) -> str:
        key = hashlib.sha1(f"{voice}|{text}".encode()).hexdigest()[:20]
        return os.path.join(self.cache_dir, key + ".wav")

    def say(self, npc, text: str, node, important: bool = False) -> bool:
        """Demande à l'habitant de prononcer `text` ; `node` est son modèle 3D (son spatialisé)."""
        if not self.enabled or not text.strip():
            return False
        voice = self.bank.voice_for(npc)
        if voice is None:
            return False
        if self._pending >= self.max_pending and not important:
            self.stats["dropped"] += 1
            return False
        path = self.path_for(text, voice)
        self._pending += 1
        if os.path.exists(path):
            self.stats["cached"] += 1
            self._done.put((npc.id, path, voice, node, None))
        else:
            self._jobs.put((npc.id, text, voice, node, path))
        return True

    def _worker(self) -> None:
        while True:
            npc_id, text, voice, node, path = self._jobs.get()
            try:
                self.bank.synth_to_wav(text, voice, path)
                self.stats["synth"] += 1
                self._done.put((npc_id, path, voice, node, None))
            except Exception as exc:
                self.stats["errors"] += 1
                self._done.put((npc_id, None, voice, node, exc))

    def poll(self) -> list[str]:
        """À appeler à chaque image : lance la lecture des répliques prêtes. Renvoie les fichiers joués."""
        played = []
        while not self._done.empty():
            npc_id, path, voice, node, err = self._done.get()
            self._pending = max(0, self._pending - 1)
            if err is not None or path is None:
                continue
            played.append(path)
            self.stats["spoken"] += 1
            if self.audio3d is None or node is None or node.isEmpty():
                continue
            old = self.playing.get(npc_id)
            if old is not None:
                old.stop()
            snd = self.base.loader.loadSfx(path)
            snd.setPlayRate(voice.play_rate)
            self.audio3d.attachSoundToObject(snd, node)
            self.audio3d.setSoundMinDistance(snd, 2.5)
            snd.play()
            self.playing[npc_id] = snd
        return played
