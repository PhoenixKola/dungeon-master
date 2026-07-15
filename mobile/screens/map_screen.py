from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle

from mobile.theme import COLORS, FONT_SIZES, SPACING, with_alpha
from mobile.widgets import CardPanel, Chip, ScreenHeader, make_navbar

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])

DIR_VEC = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}


class _MapCanvas(Widget):
    """Draws the discovered world: visited rooms linked by the paths you
    walked, '?' markers for exits you haven't taken, gold for where you are."""

    def __init__(self, ctrl, **kwargs):
        super().__init__(**kwargs)
        self.ctrl = ctrl
        self._coords = None
        self.bind(pos=self.redraw, size=self.redraw)

    def _layout(self):
        """BFS the room graph into grid coords (rooms are compass-laid)."""
        if self._coords is not None:
            return self._coords
        rooms = self.ctrl.game.base_rooms
        coords = {"village_square": (0, 0)}
        queue = ["village_square"]
        while queue:
            rid = queue.pop(0)
            room = rooms.get(rid, {})
            links = dict(room.get("exits", {}))
            links.update(room.get("hidden_exits", {}))
            for d, target in links.items():
                if target in coords or d not in DIR_VEC:
                    continue
                dx, dy = DIR_VEC[d]
                cx, cy = coords[rid]
                pos = (cx + dx, cy + dy)
                if pos in coords.values():
                    continue  # non-euclidean corner: skip rather than overlap
                coords[target] = pos
                queue.append(target)
        self._coords = coords
        return coords

    def redraw(self, *_):
        self.canvas.clear()
        if not self.ctrl.has_player():
            return
        game = self.ctrl.game
        p = game.player
        coords = self._layout()
        visited = [r for r in p.rooms_visited if r in coords]
        if not visited:
            return

        frontier = set()
        revealed = p.flags.get("revealed_exits", {})
        for rid in visited:
            room = game.rooms.get(rid, {})
            links = dict(room.get("exits", {}))
            for d in revealed.get(rid, []):
                hidden = room.get("hidden_exits", {})
                if d in hidden:
                    links[d] = hidden[d]
            for t in links.values():
                if t in coords and t not in p.rooms_visited:
                    frontier.add(t)

        shown = set(visited) | frontier
        xs = [coords[r][0] for r in shown]
        ys = [coords[r][1] for r in shown]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cols = max_x - min_x + 1
        rows = max_y - min_y + 1
        pad = dp(26)
        cell = min(dp(64), max(dp(34),
                               min((self.width - pad * 2) / max(1, cols),
                                   (self.height - pad * 2) / max(1, rows))))
        ox = self.x + (self.width - cols * cell) / 2 - min_x * cell
        oy = self.y + (self.height - rows * cell) / 2 - min_y * cell

        def center(rid):
            gx, gy = coords[rid]
            return ox + gx * cell + cell / 2, oy + gy * cell + cell / 2

        with self.canvas:
            # paths you actually walked
            drawn = set()
            Color(*COLORS["border"])
            for rid in visited:
                for t in game.rooms.get(rid, {}).get("exits", {}).values():
                    if t in p.rooms_visited and t in coords:
                        key = tuple(sorted((rid, t)))
                        if key in drawn:
                            continue
                        drawn.add(key)
                        x1, y1 = center(rid)
                        x2, y2 = center(t)
                        Line(points=[x1, y1, x2, y2], width=dp(1.4))

            half = cell * 0.30
            # unexplored
            for rid in frontier:
                x, y = center(rid)
                Color(*with_alpha(COLORS["muted"], 0.18))
                RoundedRectangle(pos=(x - half, y - half),
                                 size=(half * 2, half * 2), radius=[dp(5)])
                Color(*COLORS["border"])
                Line(rounded_rectangle=(x - half, y - half, half * 2,
                                        half * 2, dp(5)), width=dp(1))
            # visited
            for rid in visited:
                x, y = center(rid)
                current = rid == p.location
                Color(*(COLORS["gold"] if current
                        else with_alpha(COLORS["accent"], 0.22)))
                RoundedRectangle(pos=(x - half, y - half),
                                 size=(half * 2, half * 2), radius=[dp(5)])
                Color(*(COLORS["gold"] if current else COLORS["accent"]))
                Line(rounded_rectangle=(x - half, y - half, half * 2,
                                        half * 2, dp(5)),
                     width=dp(2) if current else dp(1))

        # '?' glyphs need real labels (canvas has no text)
        for child in list(self.children):
            self.remove_widget(child)
        for rid in frontier:
            x, y = center(rid)
            lbl = Label(text="?", font_size=dp(FONT_SIZES["small"]), bold=True,
                        color=COLORS["muted"], size_hint=(None, None),
                        size=(half * 2, half * 2))
            lbl.center = (x, y)
            self.add_widget(lbl)


class MapScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="map", **kwargs)
        self.ctrl = ctrl

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        self._count_chip = Chip(text="0 / 24", color=COLORS["accent"])
        root.add_widget(ScreenHeader(title="World Map",
                                     right_widget=self._count_chip))

        body = BoxLayout(orientation="vertical", padding=[LG, MD], spacing=MD)
        card = CardPanel(padding=SM)
        self._map = _MapCanvas(ctrl)
        card.add_widget(self._map)
        body.add_widget(card)

        legend = BoxLayout(orientation="horizontal", size_hint_y=None,
                           height=dp(30), spacing=SM)
        legend.add_widget(Chip(text="You are here", color=COLORS["gold"]))
        legend.add_widget(Chip(text="Explored", color=COLORS["accent"]))
        legend.add_widget(Chip(text="? Unexplored", color=COLORS["muted"]))
        legend.add_widget(Widget())
        body.add_widget(legend)

        self._here_lbl = Label(text="", font_size=dp(FONT_SIZES["small"]),
                               color=COLORS["muted"], halign="left",
                               valign="middle", size_hint_y=None, height=dp(22))
        self._here_lbl.bind(size=self._here_lbl.setter("text_size"))
        body.add_widget(self._here_lbl)
        root.add_widget(body)

        self._nav = make_navbar(self, ctrl, "Map")
        root.add_widget(self._nav)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def on_enter(self, *args):
        self._nav.set_active("Map")
        self._nav.set_enabled("Shop", self.ctrl.has_shop())
        self.refresh()

    def refresh(self):
        if not self.ctrl.has_player():
            return
        game = self.ctrl.game
        p = game.player
        self._count_chip.text = f"{len(p.rooms_visited)} / {len(game.base_rooms)}"
        room = self.ctrl.get_current_room_summary()
        self._here_lbl.text = f"You are in {room.get('name', '')}."
        self._map.redraw()
