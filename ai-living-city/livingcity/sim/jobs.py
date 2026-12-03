"""Métiers accessibles au joueur : candidature, horaires, service, salaire."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class JobDef:
    key: str
    title: str
    building_kind: str
    wage_per_hour: float
    start: float
    end: float
    items: tuple[str, ...]          # ce que les clients demandent
    min_reputation: float = -15.0


JOBS = {
    "serveur": JobDef("serveur", "serveur", "cafe", 14.0, 8, 16,
                      ("un café", "un thé", "un croissant", "un sandwich", "un jus d'orange")),
    "barman": JobDef("barman", "barman", "bar", 16.0, 18, 24,
                     ("une bière", "un verre de vin", "un soda", "un cocktail", "de l'eau pétillante")),
    "caissier": JobDef("caissier", "caissier", "shop", 13.0, 9, 17,
                       ("encaisser des fruits", "encaisser du pain", "encaisser du lait", "rendre la monnaie", "encaisser un journal")),
    "mecanicien": JobDef("mecanicien", "mécanicien", "garage", 18.0, 8, 17,
                         ("changer un pneu", "faire une vidange", "réparer les freins", "remplacer une batterie"),
                         min_reputation=-5.0),
    "livreur": JobDef("livreur", "livreur", "depot", 12.0, 7, 15,
                      ("trier des colis", "charger la camionnette", "scanner les colis", "préparer une tournée")),
}


def job_for_building(kind: str) -> JobDef | None:
    for j in JOBS.values():
        if j.building_kind == kind:
            return j
    return None


def in_shift(job: JobDef, hour: float) -> bool:
    return job.start <= hour < job.end if job.end <= 24 else (hour >= job.start or hour < job.end - 24)
