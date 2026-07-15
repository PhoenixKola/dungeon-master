from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, RARITY_COLORS, SPACING
from mobile.widgets import (
    AccentButton, AutoLabel, GoldButton, GhostButton, ThemedButton,
    ScreenHeader, CardPanel, Chip, EmptyState, MutedLabel, Toast, make_navbar,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class ShopScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="shop", **kwargs)
        self.ctrl = ctrl

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        self._gold_chip = Chip(text="0 gold", color=COLORS["gold"])
        self._header = ScreenHeader(title="Shop", right_widget=self._gold_chip)
        root.add_widget(self._header)

        self._discount_wrap = BoxLayout(orientation="horizontal", size_hint_y=None,
                                        height=0, padding=[LG, 0])
        self._discount_chip = Chip(text="", color=COLORS["good"])
        self._discount_wrap.add_widget(self._discount_chip)
        root.add_widget(self._discount_wrap)

        # Two modes rather than one endless scroll: on a phone, buying and
        # selling are separate intents.
        self._mode = "buy"
        tabs = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(44), spacing=SM, padding=[LG, SM, LG, 0])
        self._buy_tab = ThemedButton(text="Buy", font_size=dp(FONT_SIZES["small"]))
        self._buy_tab.bind(on_release=lambda _: self._set_mode("buy"))
        self._sell_tab = ThemedButton(text="Sell", font_size=dp(FONT_SIZES["small"]))
        self._sell_tab.bind(on_release=lambda _: self._set_mode("sell"))
        for b in (self._buy_tab, self._sell_tab):
            b.height = dp(44)
            tabs.add_widget(b)
        root.add_widget(tabs)

        sv = ScrollView(do_scroll_x=False)
        self._items_layout = GridLayout(cols=1, spacing=MD, size_hint_y=None,
                                        padding=[LG, SM, LG, LG])
        self._items_layout.bind(minimum_height=self._items_layout.setter("height"))
        sv.add_widget(self._items_layout)
        root.add_widget(sv)

        self._nav = make_navbar(self, ctrl, "Shop")
        root.add_widget(self._nav)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def on_enter(self, *args):
        self._nav.set_active("Shop")
        self._nav.set_enabled("Shop", True)
        self.refresh()

    def refresh(self):
        summary = self.ctrl.get_player_summary()
        self._gold_chip.text = f"{summary.get('gold', 0)} gold"
        self._header.title_lbl.text = self.ctrl.get_shop_name() or "Shop"

        discount = self.ctrl.get_discount()
        if discount:
            self._discount_chip.text = f"{discount}% off today"
            self._discount_wrap.height = dp(30)
            self._discount_wrap.opacity = 1
        else:
            self._discount_wrap.height = 0
            self._discount_wrap.opacity = 0

        self._sync_tabs()
        self._items_layout.clear_widgets()
        if self._mode == "sell":
            self._render_sell(summary)
            return

        items = self.ctrl.get_shop_items()
        if not items:
            self._items_layout.add_widget(
                EmptyState("·", "Nothing for sale",
                           "This keeper has no goods right now.",
                           size_hint_y=None, height=dp(300)))
            return

        for item in items:
            card = self._make_item_card(item, summary.get("gold", 0))
            self._items_layout.add_widget(card)

    def _set_mode(self, mode):
        self._mode = mode
        self.refresh()

    def _sync_tabs(self):
        for btn, mode in ((self._buy_tab, "buy"), (self._sell_tab, "sell")):
            active = self._mode == mode
            btn._bg_color = COLORS["accent"] if active else COLORS["panel_3"]
            btn._fg_color = COLORS["bg_2"] if active else COLORS["muted"]
            btn._on_state()

    def _render_sell(self, summary):
        rows = self.ctrl.get_sellable_items()
        if not rows:
            self._items_layout.add_widget(
                EmptyState("·", "Nothing to sell",
                           "Quest items and gear you're wearing can't be sold.",
                           size_hint_y=None, height=dp(300)))
            return
        total = sum(r["value"] * r["count"] for r in rows)
        self._items_layout.add_widget(MutedLabel(
            text=f"{total}g if you sell everything here",
            size_hint_y=None, height=dp(22)))
        for row in rows:
            self._items_layout.add_widget(self._make_sell_card(row))

    def _make_sell_card(self, row):
        card = CardPanel(auto_height=True, padding=MD, spacing=dp(6))
        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                        spacing=SM)
        rarity_color = RARITY_COLORS.get(row["rarity"], COLORS["text"])
        label = row["name"] + (f"  x{row['count']}" if row["count"] > 1 else "")
        name = Label(text=label, font_size=dp(FONT_SIZES["body"]),
                     color=rarity_color, bold=True, halign="left", valign="middle")
        name.bind(size=name.setter("text_size"))
        top.add_widget(name)
        value = Label(text=f"+{row['value']}g", font_size=dp(FONT_SIZES["body"]),
                      color=COLORS["gold"], halign="right", valign="middle",
                      size_hint_x=None, width=dp(60))
        value.bind(size=value.setter("text_size"))
        top.add_widget(value)
        card.add_widget(top)
        card.add_widget(self._meta_row(row))
        card.add_widget(AutoLabel(text=row.get("description", ""),
                                  font_size=dp(FONT_SIZES["small"]),
                                  color=COLORS["muted"]))
        # Gold, not green: selling reads as gold-in on the desktop too.
        btn = ThemedButton(text="Sell", font_size=dp(FONT_SIZES["small"]),
                           size_hint=(None, None), size=(dp(120), dp(42)),
                           pos_hint={"right": 1},
                           bg_color=COLORS["gold"], fg_color=COLORS["bg_2"])
        btn.bind(on_release=lambda _w, iid=row["id"]: self._sell(iid))
        card.add_widget(btn)
        return card

    def _sell(self, item_id):
        result = self.ctrl.sell_item(item_id)
        if "You sell" in result:
            Toast.show(result, color=COLORS["gold"], duration=1.4)
        else:
            Toast.show(result, color=COLORS["warning"], duration=1.8)
        self.refresh()

    def _meta_row(self, item):
        """Rarity on the left, what it actually does on the right — the same
        anatomy the desktop cards use, so the two clients read alike."""
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(18),
                        spacing=SM)
        rarity = item.get("rarity", "common")
        tag = rarity.title() if rarity != "common" else item.get("type", "item").title()
        left = Label(text=tag, font_size=dp(FONT_SIZES["small"] - 1),
                     color=COLORS["muted"], halign="left", valign="middle")
        left.bind(size=left.setter("text_size"))
        row.add_widget(left)
        right = Label(text=item.get("stats", ""), bold=True,
                      font_size=dp(FONT_SIZES["small"] - 1),
                      color=COLORS["accent_2"], halign="right", valign="middle")
        right.bind(size=right.setter("text_size"))
        row.add_widget(right)
        return row

    def _make_item_card(self, item, gold):
        card = CardPanel(auto_height=True, padding=MD, spacing=dp(6))

        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                        spacing=SM)
        rarity_color = RARITY_COLORS.get(item["rarity"], COLORS["text"])
        name = Label(text=item["name"], font_size=dp(FONT_SIZES["body"]),
                     color=rarity_color, bold=True, halign="left", valign="middle")
        name.bind(size=name.setter("text_size"))
        top.add_widget(name)
        price_color = COLORS["gold"] if gold >= item["price"] else COLORS["danger"]
        price = Label(text=f"{item['price']}g", font_size=dp(FONT_SIZES["body"]),
                      color=price_color, halign="right", valign="middle",
                      size_hint_x=None, width=dp(56))
        price.bind(size=price.setter("text_size"))
        top.add_widget(price)
        card.add_widget(top)

        card.add_widget(self._meta_row(item))
        card.add_widget(AutoLabel(text=item.get("description", ""),
                                  font_size=dp(FONT_SIZES["small"]),
                                  color=COLORS["muted"]))

        buy_btn = GoldButton(text="Buy", font_size=dp(FONT_SIZES["small"]),
                             size_hint=(None, None), size=(dp(120), dp(42)),
                             pos_hint={"right": 1},
                             disabled=gold < item["price"])
        buy_btn.bind(on_release=lambda _, iid=item["id"]: self._buy(iid))
        card.add_widget(buy_btn)
        return card

    def _buy(self, item_id):
        before = self.ctrl.get_player_summary().get("gold", 0)
        self.ctrl.buy_item(item_id)
        after = self.ctrl.get_player_summary().get("gold", 0)
        if after < before:
            Toast.show("Purchased!", color=COLORS["gold"], duration=1.2)
        self.refresh()

    def _go_back(self):
        self.manager.current = "game"
