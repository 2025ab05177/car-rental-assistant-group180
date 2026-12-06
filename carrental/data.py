"""Catalog (cities, car types, fleet) loaded from data/catalog.json."""
from __future__ import annotations

import json
from pathlib import Path

from .config import DATA_DIR


class Catalog:
    def __init__(self, data_dir: Path = DATA_DIR):
        raw = json.loads((Path(data_dir) / "catalog.json").read_text(encoding="utf-8"))
        self.cities: list[str] = [c["name"] for c in raw["cities"]]
        self.cars: dict[str, dict] = {c["name"]: c for c in raw["car_types"]}
        self.fleet: dict[str, dict[str, int]] = raw["fleet"]
        self.city_alias: dict[str, str] = {}
        for c in raw["cities"]:
            self.city_alias[c["name"].lower()] = c["name"]
            for a in c.get("aliases", []):
                self.city_alias[a.lower()] = c["name"]
        self.car_alias: dict[str, str] = {}
        for c in raw["car_types"]:
            self.car_alias[c["name"].lower()] = c["name"]
            for a in c.get("aliases", []):
                self.car_alias[a.lower()] = c["name"]

    def car_types_in(self, city: str) -> list[str]:
        return [t for t in self.cars if self.fleet.get(city, {}).get(t, 0) > 0]

    def rate(self, car: str) -> int:
        return int(self.cars[car]["daily_rate"])

    def deposit(self, car: str) -> int:
        return int(self.cars[car]["deposit"])

    def min_age(self, car: str) -> int:
        return int(self.cars[car]["min_age"])
