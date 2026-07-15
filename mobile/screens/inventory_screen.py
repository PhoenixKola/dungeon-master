from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, SPACING, RARITY_COLORS, with_alpha
from mobile.widgets import (
    AccentButton, GhostButton, ThemedButton, ScreenHeader,
    CardPanel, EmptyState, Toast, make_navbar, fade_to,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class InventoryScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="inventory", **kwargs)
        self.ctrl = ctrl
        self._combat_mode = False

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        root.add_widget(ScreenHeader(title="Inventory"))

        # equipped summary card
        equip_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                               height=dp(64), padding=[LG, SM])
        self._equip_card = CardPanel(padding=[MD, dp(6)])
        self._equip_lbl = Label(text="", font_size=dp(FONT_SIZES["small"]),
                                color=COLORS["muted"], markup=True,
                                halign="left", valign="middle")
        self._equip_lbl.bind(size=self._equip_lbl.setter("text_size"))
        self._equip_card.add_widget(self._equip_lbl)
        equip_wrap.add_widget(self._equip_card)
        root.add_widget(equip_wrap)

        sv = ScrollView(do_scroll_x=False)
        self._items_layout = GridLayout(cols=1, spacing=MD, size_hint_y=None,
                                        padding=[LG, SM, LG, LG])
        self._items_layout.bind(minimum_height=self._items_layout.setter("height"))
        sv.add_widget(self._items_layout)
        root.add_widget(sv)

        # back row shown only when picking an item mid-combat
        self._back_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                                    height=0, padding=[LG, SM])
        back_btn = GhostButton(text="Back to Combat")
        back_btn.height = dp(46)
        back_btn.bind(on_release=lambda _: self._go_back())
        self._back_wrap.add_widget(back_btn)
        root.add_widget(self._back_wrap)

        self._nav = make_navbar(self, ctrl, "Bag")
        root.add_widget(self._nav)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def set_combat_mode(self, enabled):
        self._combat_mode = enabled

    def on_enter(self, *args):
        self._nav.set_active("Bag")
        self._nav.set_enabled("Shop", self.ctrl.has_shop())
        self.refresh()

    def _sync_combat_chrome(self):
        in_combat = self._combat_mode
        self._back_wrap.height = dp(62) if in_combat else 0
        self._back_wrap.opacity = 1 if in_combat else 0
        self._nav.disabled = in_combat

    def refresh(self):
        self._sync_combat_chrome()
        equip = self.ctrl.get_equipment()
        self._equip_lbl.text = (
            f"[b][color=8ab4ff]Weapon[/color][/b]  {equip['weapon']['name']}      "
            f"[b][color=8ab4ff]Armor[/color][/b]  {equip['armor']['name']}      "
            f"[b][color=8ab4ff]Trinket[/color][/b]  {equip['accessory']['name']}")

        self._items_layout.clear_widgets()
        items = self.ctrl.get_inventory()
        if not items:
            self._items_layout.add_widget(
                EmptyState("·", "Your bag is empty",
                           "Loot enemies and search rooms to fill it.",
                           size_hint_y=None, height=dp(300)))
            return
        for item in items:
            self._items_layout.add_widget(self._make_item_card(item))

    def _make_item_card(self, item):
        card = CardPanel(size_hint_y=None, height=dp(112), padding=MD, spacing=SM)

        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26))
        rarity_color = RARITY_COLORS.get(item["rarity"], COLORS["text"])
        name_text = item["name"] + (f"  x{item['count']}" if item["count"] > 1 else "")
        name = Label(text=name_text, font_size=dp(FONT_SIZES["body"]), bold=True,
                     color=rarity_color, halign="left", valign="middle")
        name.bind(size=name.setter("text_size"))
        top.add_widget(name)
        tag = item["rarity"].title() if item["rarity"] != "common" else item["type"].title()
        tag_lbl = Label(text=tag, font_size=dp(FONT_SIZES["tiny"]),
                        color=COLORS["muted"], halign="right", valign="middle",
                        size_hint_x=0.4)
        tag_lbl.bind(size=tag_lbl.setter("text_size"))
        top.add_widget(tag_lbl)
        card.add_widget(top)

        btns = BoxLayout(orientation="horizontal", spacing=SM, size_hint_y=None,
                         height=dp(44))
        if item["type"] == "consumable":
            use_btn = AccentButton(text="Use", font_size=dp(FONT_SIZES["small"]))
            use_btn.height = dp(44)
            use_btn.bind(on_release=lambda _, iid=item["id"]: self._use(iid))
            btns.add_widget(use_btn)
        elif item["type"] == "equipment":
            eq_btn = AccentButton(text="Equip", font_size=dp(FONT_SIZES["small"]))
            eq_btn.height = dp(44)
            eq_btn.bind(on_release=lambda _, iid=item["id"]: self._equip(iid))
            btns.add_widget(eq_btn)
        else:
            spacer = GhostButton(text="Quest Item", font_size=dp(FONT_SIZES["small"]),
                                 fg_color=COLORS["muted"])
            spacer.height = dp(44)
            spacer.disabled = True
            btns.add_widget(spacer)

        if item["type"] != "quest":
            drop_btn = GhostButton(text="Drop", font_size=dp(FONT_SIZES["small"]),
                                   size_hint_x=0.45)
            drop_btn.height = dp(44)
            drop_btn.bind(on_release=lambda _, iid=item["id"]: self._drop(iid))
            btns.add_widget(drop_btn)
        card.add_widget(btns)
        return card

    def _use(self, item_id):
        self.ctrl.use_item(item_id)
        if self._combat_mode:
            self._go_back()
        else:
            self.refresh()

    def _equip(self, item_id):
        result = self.ctrl.equip_item(item_id)
        if result:
            Toast.show(result, color=COLORS["good"], duration=1.6)
        self.refresh()

    def _drop(self, item_id):
        self.ctrl.drop_item(item_id)
        self.refresh()

    def _go_back(self):
        self._combat_mode = False
        self._nav.disabled = False
        fade_to(self.manager, "combat")
