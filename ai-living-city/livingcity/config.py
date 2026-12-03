"""Réglages du jeu. Modifiables via variables d'environnement LIVINGCITY_*."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(f"LIVINGCITY_{name}", default)


@dataclass
class SimConfig:
    seed: int = int(_env("SEED", "1337"))
    population: int = int(_env("POPULATION", "260"))
    blocks: int = int(_env("BLOCKS", "5"))          # quartier de blocks x blocks
    block_size: float = 70.0
    road_width: float = 14.0
    sidewalk_inset: float = 2.0
    traffic_cars: int = int(_env("CARS", "22"))
    time_scale: float = float(_env("TIME_SCALE", "20"))  # secondes de jeu par seconde réelle
    start_hour: float = 8.0
    # Niveaux de simulation (distance au joueur le plus proche, en mètres)
    lod_active_radius: float = 70.0
    lod_near_radius: float = 220.0
    near_tick: float = 0.5          # secondes réelles entre deux mises à jour "proche"
    far_buckets: int = 8            # les PNJ lointains sont répartis en paquets
    far_tick: float = 0.25          # un paquet lointain est mis à jour toutes les far_tick s


@dataclass
class AIConfig:
    provider: str = _env("AI_PROVIDER", "auto")    # auto | claude | offline
    model: str = _env("AI_MODEL", "claude-opus-5-5")
    effort: str = _env("AI_EFFORT", "low")         # dialogue temps réel : effort bas
    max_tokens: int = 1200
    timeout_s: float = 25.0


@dataclass
class GameConfig:
    sim: SimConfig = field(default_factory=SimConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    player_name: str = _env("PLAYER_NAME", "Alex")
    shadows: bool = _env("SHADOWS", "0") == "1"
    save_path: str = _env("SAVE", os.path.join(os.path.expanduser("~"), ".ai-living-city-save.json"))
