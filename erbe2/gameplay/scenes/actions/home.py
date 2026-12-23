"""Peter's house: exterior, apartment and bathroom."""
from __future__ import annotations

from ....i18n import Block, T

from ..ids import ApartmentObject, BathroomObject, HouseExteriorObject
from .base import I, M, SceneActions, SceneId, V

RECONCILIATION_LINES = Block("home.reconciliation_lines", [
    ("Wieder einmal konntest Du das Herz von Lolita", 5),
    ("erobern.", 15),
    ("Beim Abendessen erfährst Du, dass Dein Onkel eine", 30),
    ("Freundin hatte, die in einem Haus in den Bergen wohnt.", 40),
    ("Vielleicht kann sie Dir weiterhelfen.", 55),
])

WATER_SAVING_ADVICE = Block("home.water_saving_advice", [
    [
        ("Das Umweltbundesamt meint:", 5),
        ("Duschen spart gegenüber einem Vollbad etwa 100 Liter", 15),
        ("Trinkwasser! Wer ein Übriges zum Wassersparen tun will,", 25),
        ("stattet seine Dusche mit einem Sparduschkopf und evtl.", 35),
        ("einem Duschunterbrecher aus (ein Knopfdruck stoppt den", 45),
        ("Wasserfluss - Die Wassertemperatur bleibt weitgehend", 55),
    ],
    [("erhalten).", 5)],
])


class HouseExteriorActions(SceneActions):
    SCENE = SceneId.HouseExterior

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        H = HouseExteriorObject
        match (o, v):
            case (H.FrontDoor, V.Examine) | (H.Subway, V.Examine):
                self.text(M.NothingSpecial)
            case (H.FrontDoor, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    self._state.player_x, self._state.player_y = 130, 50
                    return SceneId.Apartment
            case (H.FrontDoor, V.Open):
                self.text(T("home.house_exterior.alle_deine_versuche_bleiben", "Alle Deine Versuche bleiben erfolglos."))
            case (H.FrontDoor, V.Close):
                self.set_overlay_pair(1, 0)
            case (H.Subway, V.Use | V.GoTo):
                self._state.player_x, self._state.player_y = 501, 65
                return SceneId.CityCenter
            case (H.GardenGnome, V.Examine):
                if self.has(I.HouseKey):
                    self.text(M.NothingSpecial)
                else:
                    self.give_item(I.HouseKey, T("home.house_exterior.unter_dem_zwerg_findest", "Unter dem Zwerg findest Du einen Hausschlüssel."))
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


class ApartmentActions(SceneActions):
    SCENE = SceneId.Apartment

    def __init__(self, state, game_interface, overlays, modal_scene):
        super().__init__(state, game_interface, overlays)
        self._modal_scene = modal_scene
        self._reconciliation_pending = False

    def complete_modal(self, selected_option):
        if not self._reconciliation_pending:
            return None
        self._reconciliation_pending = False
        self._modal_scene.clear()
        self._state.story_progress_flags |= 0x0020
        return SceneId.HouseExterior

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        A = ApartmentObject
        match (o, v):
            case (A.FrontDoor, V.Examine) | (A.BathroomDoor, V.Examine) | (A.Stain, V.Examine):
                self.text(M.NothingSpecial)
            case (A.FrontDoor, V.Use | V.GoTo):
                return self._leave_through_front_door()
            case (A.FrontDoor, V.Open):
                self.set_overlay_pair(0, 1)
            case (A.FrontDoor, V.Close):
                self.set_overlay_pair(1, 0)
            case (A.BathroomDoor, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0004:
                    self._state.player_x, self._state.player_y = 60, 60
                    return SceneId.Bathroom
            case (A.BathroomDoor, V.Open):
                self.set_overlay_pair(2, 3)
            case (A.BathroomDoor, V.Close):
                self.set_overlay_pair(3, 2)
            case (A.LampCabinet, V.Examine):
                self._search_lamp_cabinet()
            case (A.LampCabinet, V.Open):
                self.set_overlay_pair(4, 5)
            case (A.LampCabinet, V.Close):
                self.set_overlay_pair(5, 4)
            case (A.CleaningCabinet, V.Examine):
                self._search_cleaning_cabinet()
            case (A.CleaningCabinet, V.Open):
                self.set_overlay_pair(6, 7)
            case (A.CleaningCabinet, V.Close):
                self.set_overlay_pair(7, 6)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None

    def _leave_through_front_door(self):
        if not self.overlay_mask() & 0x0001:
            return None
        if self._state.story_progress_flags == 0x001F:
            self._modal_scene.show("PeterLolita.fdl")
            self._interface.show_modal_text(31, RECONCILIATION_LINES)
            self._reconciliation_pending = True
            return None
        return SceneId.HouseExterior

    def _search_lamp_cabinet(self):
        s = self._state
        if (s.story_progress_flags & 0x0010) or not (self.overlay_mask() & 0x0010) or s.bathroom_light_on:
            self.text(M.NothingSpecial)
        elif not self.has(I.LightBulb):
            self.give_item(I.LightBulb, T("home.apartment.du_findest_eine_gluehlampe", "Du findest eine Glühlampe."))
        elif not self.has(I.EnergySavingBulb):
            self.give_item(I.EnergySavingBulb, T("home.apartment.du_findest_eine_energiesparlampe", "Du findest eine Energiesparlampe."))
        else:
            self.text(M.NothingSpecial)

    def _search_cleaning_cabinet(self):
        if not self.overlay_mask() & 0x0040:
            self.text(M.NothingSpecial)
        elif not self.has(I.StainRemover):
            self.give_item(I.StainRemover, T("home.apartment.du_findest_ein_fleckenentfernungsmit", "Du findest ein Fleckenentfernungsmittel."))
        elif not self.has(I.HomeRemedy):
            self.give_item(I.HomeRemedy, T("home.apartment.du_findest_ein_hausmittel", "Du findest ein Hausmittel."))
        else:
            self.text(M.NothingSpecial)


class BathroomActions(SceneActions):
    SCENE = SceneId.Bathroom

    def __init__(self, state, game_interface, overlays, animations, palette):
        super().__init__(state, game_interface, overlays)
        self._animations = animations
        self._palette = palette

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        B = BathroomObject
        match (o, v):
            case (B.Door, V.Examine) | (B.Shower, V.Examine) | (B.Bathtub, V.Examine) | (B.LightSwitch, V.Examine):
                self.text(M.NothingSpecial)
            case (B.Door, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    self._state.player_x, self._state.player_y = 288, 35
                    return SceneId.Apartment
            case (B.Door, V.Open):
                self.set_overlay_pair(0, 1)
            case (B.Door, V.Close):
                self.set_overlay_pair(1, 0)
            case (B.Shower, V.Use):
                self._interface.play_click()
                self._animations.start(0, lambda: self.text(T("home.bathroom.jetzt_fuehlst_du_dich", "Jetzt fühlst Du Dich wie neugeboren.")))
            case (B.Lamp, V.Examine):
                self.text(M.NothingSpecial if self._state.story_progress_flags & 0x0010
                          else T("home.bathroom.die_gluehbirne_ist_kaputt", "Die Glühbirne ist kaputt."))
            case (B.Bathtub, V.Use):
                self._interface.show_advice_text_pages(10, WATER_SAVING_ADVICE)
            case (B.LightSwitch, V.Use):
                self._toggle_light()
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None

    def _toggle_light(self):
        if not self._state.story_progress_flags & 0x0010:
            self.text(T("home.bathroom.nichts_passiert", "Nichts passiert."))
            return
        self._state.bathroom_light_on = not self._state.bathroom_light_on
        if self._state.bathroom_light_on:
            self._palette.use_primary_palette()
        else:
            self._palette.use_alternate_palette()
