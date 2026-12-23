"""Rural locations: village station, aunt's house, backyard, shed and the construction site."""
from __future__ import annotations

from ....i18n import Block, T

from ..ids import (AuntLivingRoomObject, AuntsBathroomObject, BackyardObject, ConstructionSiteObject,
                   RuralDisposalObject, WasteStorageObject)
from .base import I, M, SceneActions, SceneId, V

GREENER_TRANSPORT_HINT = Block("rural.greener_transport_hint", [
    ("Das Umweltbundesamt meint:", 5),
    ("Vielleicht solltest Du Dich erst einmal nach einem", 15),
    ("umweltfreundlicheren Verkehrsmittel umsehen.", 25),
])

ENDING_TEXT = Block("rural.ending_text", [
    [
        ("Der freundliche junge Mann entpuppt sich als Ver-", 5),
        ("treter einer Umweltorganisation, die schon lange", 15),
        ("Deinem Onkel auf den Fersen war. Nach einem langen", 25),
        ("Gespräch mit dem jungen Mann entschliesst Du Dich,", 35),
        ("Dein gesamtes Erbe dieser Organisation zu übertragen.", 45),
        ("Die Umweltorganisation verpflichtet sich dafür, die", 55),
    ],
    [
        ("von Deinem Onkel verursachten Schäden soweit wie", 5),
        ("möglich zu beheben.", 15),
        ("Lolita liest von Deiner Entscheidung in der Zeitung", 30),
        ("und findet Dich grossartig.", 40),
    ],
])


class RuralDisposalActions(SceneActions):
    SCENE = SceneId.RuralDisposal

    def __init__(self, game_interface):
        super().__init__(None, game_interface)

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        R = RuralDisposalObject
        match (o, v):
            case (R.CityTrain, V.Examine) | (R.Taxi, V.Examine) | (R.HayWagon, V.Examine):
                self.text(M.NothingSpecial)
            case (R.CityTrain, V.Use | V.GoTo):
                return SceneId.TrainStation
            case (R.Taxi, V.Use):
                self._interface.show_advice_text(10, GREENER_TRANSPORT_HINT)
            case (R.HayWagon, V.Use | V.GoTo):
                return SceneId.Backyard
            case (R.BulkyWastePile, V.Examine):
                self.text(T("rural.rural_disposal.dies_ist_eine_sperrmuellsammlung", "Dies ist eine Sperrmüllsammlung."))
            case (R.HazardousWasteContainer, V.Examine):
                self.text(T("rural.rural_disposal.dies_ist_ein_sondermuell", "Dies ist ein Sondermüll-Container."))
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


class BackyardActions(SceneActions):
    SCENE = SceneId.Backyard

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        B = BackyardObject
        if v is V.Examine and o is not None:
            self.text(M.NothingSpecial)
            return None
        match (o, v):
            case (B.ShedGate, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    return SceneId.WasteStorage
            case (B.ShedGate, V.Open):
                self.set_overlay_pair(0, 1)
            case (B.ShedGate, V.Close):
                self.set_overlay_pair(1, 0)
            case (B.Shovel, V.Take):
                self.update_enabled(clear_bits=0x0002)
                self.set_overlay_bits(0x0010)
                self.give_item(I.Shovel, M.Success)
            case (B.TrashCan, V.Open):
                self.set_overlay_pair(2, 3)
            case (B.TrashCan, V.Close):
                self.set_overlay_pair(3, 2)
            case (B.Path, V.Use | V.GoTo):
                return SceneId.RuralDisposal
            case (B.Stairs, V.Use | V.GoTo):
                self._state.player_x, self._state.player_y = 250, 55
                return SceneId.AuntLivingRoom
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


class AuntLivingRoomActions(SceneActions):
    SCENE = SceneId.AuntLivingRoom

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        A = AuntLivingRoomObject
        match (o, v):
            case (A.BathroomDoor, V.Examine) | (A.ExteriorDoor, V.Examine) | (A.Aunt, V.Examine):
                self.text(M.NothingSpecial)
            case (A.BathroomDoor, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0004:
                    return SceneId.AuntsBathroom
            case (A.BathroomDoor, V.Open):
                self.set_overlay_pair(2, 3)
            case (A.BathroomDoor, V.Close):
                self.set_overlay_pair(3, 2)
            case (A.ExteriorDoor, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    return SceneId.Backyard
            case (A.ExteriorDoor, V.Open):
                self.set_overlay_pair(0, 1)
            case (A.ExteriorDoor, V.Close):
                self.set_overlay_pair(1, 0)
            case (A.Television, V.Examine):
                self.text(T("rural.aunt_living_room.in_der_glotze_laeuft", "In der Glotze läuft gerade Werbung."))
            case (A.Aunt, V.Talk):
                self._talk_to_aunt()
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None

    def _talk_to_aunt(self):
        s = self._state
        if not self.has(I.BankAuthorizationCopy):
            self.text(T("rural.aunt_living_room.beweise_mir_dass_du", "Beweise mir, dass Du der Neffe von Bruno bist!"))
        elif s.environmental_task_flags == 0x01FF:
            self.text(T("rural.aunt_living_room.jetzt_nicht_nach_der", "Jetzt nicht. Nach der Werbung kommt Columbo."))
        elif s.environmental_task_flags == 0x00FF:
            self.text(T("rural.aunt_living_room.also_gut_hier_ist", "Also gut, hier ist der Schlüssel. Nun verschwinde."))
            s.inventory.remove(I.LockerKey)
            s.inventory.add(I.TwoKeys)
            self._interface.notify_inventory_changed()
            s.environmental_task_flags |= 0x0100
        else:
            self.text(T("rural.aunt_living_room.mein_haus_benoetigt_dringend", "Mein Haus benötigt dringend etwas Pflege!"))


class AuntsBathroomActions(SceneActions):
    SCENE = SceneId.AuntsBathroom

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        A = AuntsBathroomObject
        match (o, v):
            case (A.Faucet, V.Examine):
                self.text(M.NothingSpecial if self._state.environmental_task_flags & 0x0080
                          else T("rural.aunts_bathroom.der_wasserhahn_tropft", "Der Wasserhahn tropft!"))
            case (A.PlumbingCabinet, V.Examine):
                self._search_plumbing_cabinet()
            case (A.PlumbingCabinet, V.Open):
                self.set_overlay_pair(2, 3)
            case (A.PlumbingCabinet, V.Close):
                self.set_overlay_pair(3, 2)
            case (A.Toilet, V.Examine):
                clogged = (self.overlay_mask() & 0x0010) and not (self._state.environmental_task_flags & 0x0040)
                self.text(T("rural.aunts_bathroom.die_toilette_ist_verstopft", "Die Toilette ist verstopft!") if clogged else M.NothingSpecial)
            case (A.Toilet, V.Open):
                self.set_overlay_pair(4, 5)
            case (A.Toilet, V.Close):
                self.set_overlay_pair(5, 4)
            case (A.Door, V.Examine) | (A.DrainCleaner, V.Examine):
                self.text(M.NothingSpecial)
            case (A.Door, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    self._state.player_x, self._state.player_y = 40, 60
                    return SceneId.AuntLivingRoom
            case (A.Door, V.Open):
                self.set_overlay_pair(0, 1)
            case (A.Door, V.Close):
                self.set_overlay_pair(1, 0)
            case (A.DrainCleaner, V.Take):
                self.update_enabled(clear_bits=0x0010)
                self.set_overlay_bits(0x0040)
                self.give_item(I.ChemicalDrainCleaner, M.Success)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None

    def _search_plumbing_cabinet(self):
        if not self.overlay_mask() & 0x0004:
            self.text(M.NothingSpecial)
        elif not self.has(I.PipeSeal):
            self.give_item(I.PipeSeal, T("rural.aunts_bathroom.du_findest_eine_dichtung", "Du findest eine Dichtung mit Schraubenschlüssel."))
        elif not self.has(I.DrainSnake):
            self.give_item(I.DrainSnake, T("rural.aunts_bathroom.du_findest_eine_rohrreinigungsspiral", "Du findest eine Rohrreinigungsspirale."))
        else:
            self.text(M.NothingSpecial)


class WasteStorageActions(SceneActions):
    SCENE = SceneId.WasteStorage

    _WASTE = {
        WasteStorageObject.WashingMachine: (2, I.WashingMachine),
        WasteStorageObject.Dresser: (3, I.Dresser),
        WasteStorageObject.Refrigerator: (4, I.Refrigerator),
        WasteStorageObject.PaintRemnants: (5, I.PaintRemnants),
        WasteStorageObject.ExpiredMedicines: (6, I.ExpiredMedicines),
        WasteStorageObject.Pesticide: (7, I.Pesticide),
    }

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        W = WasteStorageObject
        if v is V.Examine and o is not None:
            self.text(M.NothingSpecial)
            return None
        if v is V.Take and o in self._WASTE:
            overlay_bit, item = self._WASTE[o]
            self.update_enabled(clear_bits=1 << o.value)
            self.set_overlay_bits(1 << overlay_bit)
            self.give_item(item, M.Success)
            return None
        match (o, v):
            case (W.Door, V.Use | V.GoTo):
                if not self.overlay_mask() & 0x0002:
                    return SceneId.Backyard
            case (W.Door, V.Open):
                self.set_overlay_pair(0, 1)
            case (W.Door, V.Close):
                self.set_overlay_pair(1, 0)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


class ConstructionSiteActions(SceneActions):
    SCENE = SceneId.ConstructionSite

    def __init__(self, state, game_interface):
        super().__init__(state, game_interface)
        self._ending_pending = False

    def complete_modal(self, selected):
        if self._ending_pending:
            self._ending_pending = False
            self._state.ending_requested = True
        return None

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        C = ConstructionSiteObject
        match (o, v):
            case (C.Playground, V.Examine):
                self.text(T("rural.construction_site.weit_und_breit_keine", "Weit und breit keine Kinder zu sehen."))
            case (C.Activist, V.Examine):
                self.text(T("rural.construction_site.was_der_hier_nur", "Was der hier nur will? "))
            case (C.Activist, V.Talk):
                if not self._state.get_enabled_object_mask(SceneId.ConstructionSite) & 0x0008:
                    self.text(T("rural.construction_site.hallo", "Hallo."))
                else:
                    self._ending_pending = True
                    self._interface.show_modal_text_pages(31, ENDING_TEXT)
            case (C.Tree, V.Examine):
                self.text(T("rural.construction_site.dieser_baum_sieht_sehr", "Dieser Baum sieht sehr krank aus."))
            case (C.Building, V.Examine):
                self.text(M.NothingSpecial)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None
