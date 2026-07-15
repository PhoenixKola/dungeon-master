
from __future__ import annotations

import json
from pathlib import Path

import requests


ROOT_DIR = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT_DIR / "content"
OPEN5E_URL = "https://api.open5e.com/v1/monsters/"


def import_monsters(limit: int = 10, challenge_max: str | None = None):
    params = {"limit": limit}
    if challenge_max:
        params["cr__lte"] = challenge_max
    response = requests.get(OPEN5E_URL, params=params, timeout=20)
    response.raise_for_status()
    data = response.json().get("results", [])
    monsters = {}
    for entry in data:
        slug = entry.get("slug") or entry.get("name", "monster").lower().replace(" ", "_")
        monsters[slug] = {
            "name": entry.get("name", slug.replace("_", " ").title()),
            "hp": max(6, int(entry.get("hit_points") or 8)),
            "attack": max(2, int(entry.get("strength", 10) / 4)),
            "gold_drop": [1, 6],
            "loot_table": ["potion"],
            "xp_reward": 8,
            "skill_name": "Wild Strike",
            "skill_chance": 0.2,
            "skill_damage_bonus": 1,
            "skill_heal": 0,
            "ai_tag": "normal",
        }
    out_path = CONTENT_DIR / "open5e_monsters.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(monsters, f, indent=2)
    return out_path


if __name__ == "__main__":
    path = import_monsters()
    print(f"Saved imported monsters to {path}")
