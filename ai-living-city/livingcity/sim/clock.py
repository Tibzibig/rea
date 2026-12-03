"""Horloge du monde (temps de jeu en minutes)."""
from __future__ import annotations

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


class GameClock:
    def __init__(self, start_hour: float = 8.0, time_scale: float = 20.0):
        self.minutes = start_hour * 60.0   # minutes depuis le début (jour 0 = lundi)
        self.time_scale = time_scale       # secondes de jeu par seconde réelle

    def advance(self, real_dt: float) -> float:
        """Avance l'horloge ; renvoie le delta en minutes de jeu."""
        d = real_dt * self.time_scale / 60.0
        self.minutes += d
        return d

    @property
    def day(self) -> int:
        return int(self.minutes // 1440)

    @property
    def hour(self) -> float:
        return (self.minutes % 1440) / 60.0

    @property
    def weekday(self) -> int:
        return self.day % 7

    def label(self) -> str:
        h = self.hour
        return f"{DAYS[self.weekday].capitalize()} {int(h):02d}:{int((h % 1) * 60):02d}"

    def part_of_day(self) -> str:
        h = self.hour
        if 5 <= h < 12:
            return "le matin"
        if 12 <= h < 14:
            return "midi"
        if 14 <= h < 18:
            return "l'après-midi"
        if 18 <= h < 22:
            return "le soir"
        return "la nuit"
