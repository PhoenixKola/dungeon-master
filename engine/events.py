"""Lightweight engine -> UI event bus.

The engine still returns human-readable strings for the adventure log. This
bus runs *alongside* those returns: gameplay code calls ``emit(type, **data)``
at the moment something juicy happens (a hit lands, a crit fires, gold drops,
the player levels up), and the UI drains the queue after each command to play
sound effects, shake the screen, flash cards or float damage numbers.

Both the Tkinter desktop UI and the Kivy mobile UI drain the *same* events, so
their feedback stays consistent by construction. Adding an emit call never
changes what a method returns, so this layer is safe to extend incrementally.
"""

from dataclasses import dataclass, field


# --- Event type constants ------------------------------------------------- #
# Kept as plain strings so content/JSON and both UIs can reference them
# without importing this module.

DAMAGE = "damage"                # {source, target, target_id, amount, crit}
MISS = "miss"                    # {source, target}
HEAL = "heal"                    # {target, amount}
PLAYER_HURT = "player_hurt"      # {amount, source}
ENEMY_DEFEATED = "enemy_defeated"  # {name, monster_id}
COMBAT_START = "combat_start"    # {count}
COMBAT_END = "combat_end"        # {victory}
LEVEL_UP = "level_up"            # {level}
SPELL_RANK = "spell_rank"        # {spell, name, rank, perk}
CHARGE_FULL = "charge_full"      # {name, color, glyph}
TRANSFORM = "transform"          # {name, color, glyph, blurb, perks, turns}
TRANSFORM_END = "transform_end"  # {name}
LOOT = "loot"                    # {item_id, name}
GOLD = "gold"                    # {amount}
STATUS_APPLIED = "status_applied"  # {who, target_id, status, turns}
TELEGRAPH = "telegraph"          # {monster_id, name, skill}
CAST = "cast"                    # {spell, element}
ENTER_ROOM = "enter_room"        # {room_id, name}
ENDING = "ending"                # {ending}
SFX = "sfx"                      # {name}
MUSIC = "music"                  # {track, loop}


@dataclass
class GameEvent:
    type: str
    data: dict = field(default_factory=dict)

    def __getattr__(self, key):
        # convenience: event.amount instead of event.data["amount"]
        try:
            return self.data[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def get(self, key, default=None):
        return self.data.get(key, default)


class EventEmitter:
    """Mixin providing an event queue. Mixed into ``Game``."""

    def _init_events(self):
        self._events = []

    def emit(self, event_type, **data):
        # tolerate being called before _init_events (e.g. very early in init)
        if not hasattr(self, "_events"):
            self._events = []
        self._events.append(GameEvent(event_type, data))

    def drain_events(self):
        """Return queued events and clear the queue. UIs call this after
        every command and dispatch each event to their feedback handlers."""
        if not hasattr(self, "_events"):
            self._events = []
            return []
        events, self._events = self._events, []
        return events

    def has_events(self):
        return bool(getattr(self, "_events", None))
