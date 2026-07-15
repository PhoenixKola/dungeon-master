from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, FadeTransition
from kivy.core.window import Window

from mobile.theme import COLORS
from mobile.mobile_controller import MobileController
from mobile.screens.start_screen import StartScreen
from mobile.screens.class_select_screen import ClassSelectScreen
from mobile.screens.game_screen import GameScreen
from mobile.screens.combat_screen import CombatScreen
from mobile.screens.inventory_screen import InventoryScreen
from mobile.screens.spells_screen import SpellsScreen
from mobile.screens.dialogue_screen import DialogueScreen
from mobile.screens.shop_screen import ShopScreen
from mobile.screens.journal_screen import JournalScreen
from mobile.screens.map_screen import MapScreen
from mobile.screens.character_screen import CharacterScreen
from mobile.screens.save_load_screen import SaveLoadScreen
from mobile.screens.settings_screen import SettingsScreen


class DungeonMasterApp(App):
    title = "Dungeon Master"

    def build(self):
        Window.clearcolor = COLORS["bg"]

        self.ctrl = MobileController()
        from mobile.audio import MobileAudio
        self.ctrl.audio = MobileAudio()

        sm = ScreenManager(transition=FadeTransition(duration=0.15))
        sm.add_widget(StartScreen(self.ctrl))
        sm.add_widget(ClassSelectScreen(self.ctrl))
        sm.add_widget(GameScreen(self.ctrl))
        sm.add_widget(CombatScreen(self.ctrl))
        sm.add_widget(InventoryScreen(self.ctrl))
        sm.add_widget(SpellsScreen(self.ctrl))
        sm.add_widget(DialogueScreen(self.ctrl))
        sm.add_widget(ShopScreen(self.ctrl))
        sm.add_widget(JournalScreen(self.ctrl))
        sm.add_widget(MapScreen(self.ctrl))
        sm.add_widget(CharacterScreen(self.ctrl))
        sm.add_widget(SaveLoadScreen(self.ctrl))
        sm.add_widget(SettingsScreen(self.ctrl))

        return sm
