"""Actions triggered by using, giving or examining inventory items (IDA: HandleInventoryInteraction)."""
from __future__ import annotations

from ..i18n import Block, T

from .interaction import InteractionMessages as M
from .interaction import InteractionVerb as V
from .scenes.ids import (ApartmentObject, AuntsBathroomObject, BackyardObject, BankObject, BathroomObject,
                         CityCenterObject, ConstructionSiteObject, HouseExteriorObject)
from .scenes.ids import InventoryItemId as I
from .scenes.ids import RuralDisposalObject, SceneId, SupermarketObject, TrainStationObject

UBA = ("Das Umweltbundesamt meint:", 5)


class _Base:
    def __init__(self, scene_id, state, game_interface, overlays=None):
        self._scene_id = scene_id
        self._state = state
        self._interface = game_interface
        self._overlays = overlays

    def text(self, message):
        self._interface.set_command_text(message)

    def set_overlay_mask(self, scene, mask):
        mask &= 0xFFFF
        self._state.set_overlay_mask(scene, mask)
        self._overlays.enabled_mask = mask

    def set_overlay_pair(self, scene, enabled_bit, disabled_bit):
        self.set_overlay_mask(scene, (self._state.get_overlay_mask(scene) | (1 << enabled_bit)) & ~(1 << disabled_bit))


# --------------------------------------------------------------------------- core items
LOLITA_STORY_LINES = Block("inv.lolita_story_lines", [
    ("Nach einem kurzen Telefongespräch ist klar, dass Lolita", 5),
    ("Dir nicht bei Deiner Suche helfen will, da Du Dich schon", 15),
    ("lange nicht mehr bei ihr gemeldet hast.", 25),
    ("Du entscheidest Dich daher alles zu tun, um Lolita wieder", 40),
    ("für Dich zurückzugewinnen.", 50),
])
BICYCLE_COURIER_ADVICE = Block("inv.bicycle_courier_advice", [
    UBA,
    ("Die umweltschonende Alternative bei der Blitz-Zustellung", 15),
    ("von Briefen und anderen Kleinsendungen sind in der Stadt", 25),
    ("die Fahrradkuriere. Umweltfreundlich überwinden die", 35),
    ("jeden Stau und sind dabei oft noch schneller als die", 45),
    ("motorisierte Konkurrenz.", 55),
])
RECYCLED_COPIER_ADVICE = Block("inv.recycled_copier_advice", [
    [
        UBA,
        ("Ein umweltschonender Kopierer darf nur geringe Mengen", 15),
        ("an Schadstoffen abgeben. Es dürfen keine Einweg-", 25),
        ("Kopierpatronen oder -Kartuschen verwendet werden,", 35),
        ("gebrauchte Fotohalbleiter müssen zurückgenommen und", 45),
        ("aufgearbeitet werden. Der Kopierer muss leise und", 55),
    ],
    [
        ("voll tauglich für Recyclingpapier sein! Wer ganz", 5),
        ("sicher gehen will, achtet auf Produkte mit dem", 15),
        ("Umweltzeichen, dem blauen Umweltengel.", 25),
    ],
])
COURIER_OPTIONS = [T("inv.courier_options.0", "Blumen mit einem schnellen Autokurier oder"),
                   T("inv.courier_options.1", "Fahrradkurier mit einer Einladung zu Lolita schicken")]
BICYCLE_DESTINATIONS = [T("inv.bicycle_destinations.0", "Reisebüro"), T("inv.bicycle_destinations.1", "Bahnhof"), T("inv.bicycle_destinations.2", "Passage"), T("inv.bicycle_destinations.3", "Wohnung")]


class CoreInventoryActions(_Base):
    def __init__(self, scene_id, state, game_interface, overlays, modal_scene):
        super().__init__(scene_id, state, game_interface, overlays)
        self._modal_scene = modal_scene
        self._continuation = None

    def complete_modal(self, selected):
        if self._continuation == "courier":
            self._continuation = None
            if selected == 0:
                self._interface.show_advice_text(10, BICYCLE_COURIER_ADVICE)
            elif selected == 1:
                self._state.story_progress_flags |= 0x0002
                self._state.phone_coin_inserted = False
                self.text(T("inv.core.vielen_dank_ihr_auftrag", "Vielen Dank. Ihr Auftrag wird umgehend ausgeführt."))
            return None
        if self._continuation == "bicycle":
            return self._complete_bicycle_travel(selected)
        return None

    def dispatch(self, item, request):
        v = request.verb
        obj = request.get_scene_object
        match (item, v):
            case (I.LolitaNote, V.Examine):
                self.text(T("inv.core.ruf_mal_wieder_an", "Ruf mal wieder an. Deine Lolita. 690815"))
            case (I.LolitaNote, V.Use):
                self._use_lolita_note(obj(CityCenterObject))
            case (I.BankAuthorization, V.Examine):
                self.text(T("inv.core.eine_bankvollmacht_ueber_3", "Eine Bankvollmacht über 3 Millionen DM."))
            case (I.BankAuthorization, V.Use):
                self._use_bank_authorization(obj(BankObject))
            case (I.BankAuthorization, V.Give):
                self._give_bank_authorization(obj(BankObject))
            case (I.LockerKey, V.Examine):
                self.text(T("inv.core.sieht_wie_ein_schliessfachschluessel", "Sieht wie ein Schliessfachschlüssel aus."))
            case (I.LockerKey, V.Use):
                self.text(T("inv.core.fuer_dieses_schliessfach_benoetigt", "Für dieses Schliessfach benötigt man zwei Schlüssel.")
                          if self._scene_id is SceneId.Bank and obj(BankObject) is BankObject.Locker
                          else M.InvalidAction)
            case (I.TwoKeys, V.Examine) | (I.BankAuthorizationCopy, V.Examine) | (I.Change, V.Examine):
                self.text(M.NothingSpecial)
            case (I.TwoKeys, V.Use):
                if self._scene_id is not SceneId.Bank or obj(BankObject) is not BankObject.Locker:
                    self.text(M.InvalidAction)
                else:
                    self.set_overlay_pair(SceneId.Bank, 6, 7)
                    self._state.set_enabled_object_mask(
                        SceneId.Bank, self._state.get_enabled_object_mask(SceneId.Bank) | (1 << 11))
            case (I.CopyPaper, V.Examine):
                self.text(T("inv.core.das_papier_besteht_zu", "Das Papier besteht zu 100 Prozent aus Altpapier."))
            case (I.CopyPaper, V.Use):
                if self._scene_id is SceneId.Bank:
                    target = obj(BankObject)
                    if target is BankObject.EcoFriendlyCopier:
                        self._state.copier_paper_loaded = True
                        self.text(T("inv.core.der_kopierer_ist_betriebsbereit", "Der Kopierer ist betriebsbereit."))
                    elif target is BankObject.PollutingCopier:
                        self._interface.show_advice_text_pages(10, RECYCLED_COPIER_ADVICE)
            case (I.Money, V.Examine):
                self.text(T("inv.core.jede_menge_kohle", "Jede Menge Kohle."))
            case (I.Money, V.Give):
                if self._scene_id is SceneId.CityCenter and obj(CityCenterObject) is CityCenterObject.Beggar:
                    self.text(T("inv.core.danke_mein_junge_den", "Danke, mein Junge. Den Tausender kann ich wechseln."))
                    self._state.inventory.add(I.Change)
                    self._interface.notify_inventory_changed()
                else:
                    self.text(M.InvalidAction)
            case (I.Change, V.Use):
                if self._scene_id is SceneId.CityCenter and obj(CityCenterObject) is CityCenterObject.PublicTelephone:
                    self.text(T("inv.core.tuuuuuuuuut", "Tuuuuuuuuut."))
                    self._state.phone_coin_inserted = True
                else:
                    self.text(M.InvalidAction)
            case (I.CourierNote, V.Examine):
                self.text(T("inv.core.der_kurierdienst_schnell_und", "Der Kurierdienst. Schnell und zuverlässig. 168324"))
            case (I.CourierNote, V.Use):
                self._use_courier_note(obj(CityCenterObject))
            case (I.Bicycle, V.Examine):
                self.text(T("inv.core.vielleicht_haette_ich_doch", "Vielleicht hätte ich doch den Sportwagen nehmen sollen."))
            case (I.Bicycle, V.Use):
                self._begin_bicycle_travel()
            case _:
                self.text(M.InvalidAction)
        return None

    def _phone_ready(self, target, flag) -> bool:
        if self._scene_id is not SceneId.CityCenter or target is not CityCenterObject.PublicTelephone:
            self.text(M.InvalidAction)
        elif not self._state.phone_coin_inserted:
            self.text(T("inv.core.bitte_30_pfennig_einwerfen", "Bitte 30 Pfennig einwerfen."))
        elif self._state.story_progress_flags & flag:
            self.text(T("inv.core.die_leitung_ist_besetzt", "Die Leitung ist besetzt."))
        else:
            return True
        return False

    def _use_lolita_note(self, target):
        if self._phone_ready(target, 0x0001):
            self._state.story_progress_flags |= 0x0001
            self._state.phone_coin_inserted = False
            self._interface.show_modal_text(31, LOLITA_STORY_LINES)

    def _use_courier_note(self, target):
        if self._phone_ready(target, 0x0002):
            self._continuation = "courier"
            self._interface.show_modal_options(T("inv.core.express_kurier_guten_tag", "Express-Kurier, guten Tag. Was können wir für Sie tun? "),
                                               COURIER_OPTIONS)

    def _use_bank_authorization(self, target):
        if self._scene_id is not SceneId.Bank or target not in (BankObject.PollutingCopier,
                                                                 BankObject.EcoFriendlyCopier):
            self.text(M.InvalidAction)
        elif not self._state.copier_paper_loaded:
            self.text(T("inv.core.erst_papier_einlegen", "Erst Papier einlegen."))
        else:
            self._state.inventory.add(I.BankAuthorizationCopy)
            self._interface.notify_inventory_changed()
            self.text(M.Success)

    def _give_bank_authorization(self, target):
        if self._scene_id is not SceneId.Bank or target is not BankObject.Clerk:
            self.text(M.InvalidAction)
            return
        self.text(T("inv.core.vielen_dank_hier_sind", "Vielen Dank. Hier sind Ihre 3 Millionen DM."))
        self._state.inventory.add(I.Money)
        self._state.inventory.remove(I.BankAuthorization)
        self._interface.notify_inventory_changed()

    def _begin_bicycle_travel(self):
        if self._scene_id not in (SceneId.CityCenter, SceneId.HouseExterior, SceneId.TravelAgencyExterior,
                                  SceneId.TrainStation):
            self.text(M.InvalidAction)
            return
        self._modal_scene.show("Karte.fdl")
        self._interface.show_modal_options(T("inv.core.zu_welchem_ort_moechtest", "Zu welchem Ort möchtest Du fahren? "), BICYCLE_DESTINATIONS)
        self._continuation = "bicycle"

    def _complete_bicycle_travel(self, selected):
        if selected == 0 and not self._state.story_progress_flags & 0x0020:
            self._interface.show_modal_options(T("inv.core.du_solltest_dich_erst", "Du solltest Dich erst um die Sache mit Lolita kümmern."),
                                               BICYCLE_DESTINATIONS)
            return None
        if selected == 1 and not self._state.inventory.contains(I.TrainTicket):
            self._interface.show_modal_options(T("inv.core.du_solltest_dir_zuerst", "Du solltest Dir zuerst eine Fahrkarte besorgen."),
                                               BICYCLE_DESTINATIONS)
            return None
        self._continuation = None
        self._modal_scene.clear()
        if selected == 0:
            return SceneId.TravelAgencyExterior
        if selected == 1:
            return SceneId.TrainStation
        if selected == 2:
            self._state.player_x, self._state.player_y = 200, 65
            return SceneId.CityCenter
        if selected == 3:
            self._state.player_x, self._state.player_y = 100, 60
            return SceneId.HouseExterior
        return None


# --------------------------------------------------------------------------- household items
ENERGY_SAVING_LAMP_ADVICE = Block("inv.energy_saving_lamp_advice", [
    [
        UBA,
        ("Energiesparlampen verbrauchen nur einen Bruchteil der", 15),
        ("Energie normaler Glühbirnen (bis zu 75 Prozent weniger)", 25),
        ("und haben dabei noch eine bis zu zwanzigfach höhere", 35),
        ("Lebensdauer. Aber: Verbrauchte Energiesparlampen", 45),
        ("gehören ebenso wie Leuchtstoffröhren nicht in den", 55),
    ],
    [("Hausmüll, sondern zur Sondermüll-Sammelstelle!", 5)],
])
STAIN_REMOVAL_ADVICE = Block("inv.stain_removal_advice", [
    [
        UBA,
        ("Spezialmittel zur Fleckenentfernung können giftige", 15),
        ("und umweltschädliche Stoffe enthalten. Deshalb sollte", 25),
        ("man nach Möglichkeit auf umweltverträgliche, bewährte", 35),
        ("Hausmittel wie Seifenlauge, Soda, Essig, Zitronensaft", 45),
        ("oder Gallseife zurückgreifen.", 55),
    ],
    [("Entsprechende Tips gibt es beim Umweltbundesamt.", 5)],
])
BAGS = (I.EmptyShoppingBag, I.QuarterFullShoppingBag, I.HalfFullShoppingBag, I.NearlyFullShoppingBag,
        I.FullShoppingBag)


class HouseholdInventoryActions(_Base):
    def dispatch(self, item, request):
        v = request.verb
        obj = request.get_scene_object
        sid = self._scene_id
        if item in BAGS and v is V.Examine:
            self.text({1: T("inv.household.die_tasche_ist_leer", "Die Tasche ist leer."),
                       2: T("inv.household.die_tasche_ist_zu", "Die Tasche ist zu einem Viertel gefüllt."),
                       3: T("inv.household.die_tasche_ist_zur", "Die Tasche ist zur Hälfte gefüllt."),
                       4: T("inv.household.die_tasche_ist_fast", "Die Tasche ist fast voll.")}.get(self._state.shopping_bag_fill_level,
                                                           T("inv.household.die_tasche_ist_prall", "Die Tasche ist prall gefüllt.")))
            return
        if item in BAGS and v is V.Give:
            if sid is not SceneId.Supermarket or obj(SupermarketObject) is not SupermarketObject.Cashier:
                self.text(M.InvalidAction)
            elif self._state.shopping_bag_fill_level != 5:
                self.text(T("inv.household.hast_du_auch_bestimmt", "Hast Du auch bestimmt nichts vergessen? "))
            else:
                self._state.shop_progress_flags |= 0x0020
                self.text(T("inv.household.das_macht_siebzehn_mark", "Das macht siebzehn Mark und sechzig. Danke."))
            return
        match (item, v):
            case (I.HouseKey, V.Examine) | (I.LightBulb, V.Examine) | (I.EnergySavingBulb, V.Examine) | \
                 (I.StainRemover, V.Examine):
                self.text(M.NothingSpecial)
            case (I.HouseKey, V.Use):
                if sid is SceneId.HouseExterior and obj(HouseExteriorObject) is HouseExteriorObject.FrontDoor:
                    self.set_overlay_pair(SceneId.HouseExterior, 0, 1)
                else:
                    self.text(M.InvalidAction)
            case (I.LightBulb, V.Use):
                if sid is SceneId.Bathroom and obj(BathroomObject) is BathroomObject.Lamp:
                    self._interface.show_advice_text_pages(10, ENERGY_SAVING_LAMP_ADVICE)
                else:
                    self.text(M.InvalidAction)
            case (I.EnergySavingBulb, V.Use):
                if sid is not SceneId.Bathroom or obj(BathroomObject) is not BathroomObject.Lamp:
                    self.text(M.InvalidAction)
                else:
                    self.text(T("inv.household.perfekt", "Perfekt."))
                    self._state.inventory.remove(I.EnergySavingBulb)
                    self._interface.notify_inventory_changed()
                    self._state.story_progress_flags |= 0x0010
            case (I.StainRemover, V.Use):
                if sid is SceneId.Apartment and obj(ApartmentObject) is ApartmentObject.Stain:
                    self._interface.show_advice_text_pages(10, STAIN_REMOVAL_ADVICE)
                else:
                    self.text(M.InvalidAction)
            case (I.HomeRemedy, V.Examine):
                self.text(T("inv.household.gut_zum_entfernen_von", "Gut zum Entfernen von Flecken geeignet."))
            case (I.HomeRemedy, V.Use):
                if sid is not SceneId.Apartment or obj(ApartmentObject) is not ApartmentObject.Stain:
                    self.text(M.InvalidAction)
                else:
                    self.set_overlay_mask(SceneId.Apartment, self._state.get_overlay_mask(SceneId.Apartment) | 0x0100)
                    self._state.set_enabled_object_mask(
                        SceneId.Apartment, self._state.get_enabled_object_mask(SceneId.Apartment) & ~0x0004)
                    self.text(T("inv.household.der_teppich_sieht_wieder", "Der Teppich sieht wieder wie neu aus."))
                    self._state.story_progress_flags |= 0x0008
            case _:
                self.text(M.InvalidAction)


# --------------------------------------------------------------------------- travel and repair items
TOXIC_WASTE_DISCOVERY = Block("inv.toxic_waste_discovery", [
    ("Beim intensiven Graben stösst Du auf giftige Abfälle.", 5),
    ("Dein feiner Onkel hat seine Bauplätze für das krimi-", 20),
    ("nelle Ablagern von Chemieabfällen benutzt. Dir wird", 30),
    ("ganz anders bei dem Gedanken an die Folgen.", 40),
])
CONSTRUCTION_DOCUMENT_TEXT = Block("inv.construction_document_text", [
    ("Das scheinen Unterlagen über das letzte Bauprojekt", 5),
    ("Deines Onkels zu sein. Du entscheidest deshalb, den", 15),
    ("Bauplatz etwas genauer unter die Lupe zu nehmen.", 25),
])
DRAIN_CLEANER_ADVICE = Block("inv.drain_cleaner_advice", [
    [
        UBA,
        ("Chemische Rohrreiniger kosten Geld, belasten die Ge-", 15),
        ("wässer und sind trotzdem gegen Rohrverstopfungen", 25),
        ("machtlos. Hier helfen nur mechanische, chemikalienfreie", 35),
        ("Rohrreiniger wie Rohrreinigungsspiralen oder Saugglocken.", 45),
        ("Wer ganz sicher gehen wil, achtet auf Produkte mit dem", 55),
    ],
    [("Umweltzeichen, dem blauen Umweltengel.", 5)],
])
HAZARDOUS_WASTE_ADVICE = Block("inv.hazardous_waste_advice", [
    [
        UBA,
        ("Problemstoffe wie Reste von Pflanzenschutzmitteln,", 15),
        ("Lösemitteln (z.B.Pinselreiniger), Lacken,", 25),
        ("Fleckenmitteln, Klebstoffen usw. gehören nicht in den", 35),
        ("Hausmüll, sondern in die Sondermüllsammlung. Wer die", 45),
        ("Portokosten nicht scheut, kann Restbestände in der", 55),
    ],
    [("Originalpackung auch an den Hersteller zurückschicken.", 5)],
])


class TravelAndRepairInventoryActions(_Base):
    def __init__(self, scene_id, state, game_interface, overlays):
        super().__init__(scene_id, state, game_interface, overlays)
        self._continuation = None

    def complete_modal(self, selected):
        continuation, self._continuation = self._continuation, None
        if continuation == "shovel":
            self._state.set_enabled_object_mask(
                SceneId.ConstructionSite, self._state.get_enabled_object_mask(SceneId.ConstructionSite) | 0x0008)
        return SceneId.ConstructionSite if continuation == "document" else None

    def dispatch(self, item, request):
        v = request.verb
        obj = request.get_scene_object
        sid = self._scene_id
        env = self._state.environmental_task_flags
        match (item, v):
            case (I.TrainTicket, V.Examine):
                self.text(T("inv.travel_and_repair.zweite_klasse_nach_doedenstedt", "Zweite Klasse nach Dödenstedt und zurück."))
            case (I.TrainTicket, V.Give):
                if sid is not SceneId.TrainStation or obj(TrainStationObject) is not TrainStationObject.Conductor:
                    self.text(M.InvalidAction)
                elif self._state.inventory.contains(I.CassettePlayer):
                    return SceneId.RuralDisposal
                else:
                    self.text(T("inv.travel_and_repair.die_lange_fahrt_stehe", "Die lange Fahrt stehe ich ohne Musik nicht durch."))
            case (I.CassettePlayer | I.Batteries | I.BatteryCharger | I.Shovel | I.DrainSnake |
                  I.ChemicalDrainCleaner | I.PipeSeal, V.Examine):
                self.text(M.NothingSpecial)
            case (I.CassettePlayer, V.Use):
                self.text(M.InvalidAction if request.scene_object is not None
                          else T("inv.travel_and_repair.da_fliegt_dir_doch", "Da fliegt Dir doch glatt das Blech weg!"))
            case (I.Shovel, V.Use):
                if sid is not SceneId.ConstructionSite or \
                        obj(ConstructionSiteObject) is not ConstructionSiteObject.Playground:
                    self.text(M.InvalidAction)
                else:
                    self.set_overlay_mask(SceneId.ConstructionSite,
                                          self._state.get_overlay_mask(SceneId.ConstructionSite) | 0x0001)
                    self._continuation = "shovel"
                    self._interface.show_modal_text(31, TOXIC_WASTE_DISCOVERY)
            case (I.DrainSnake, V.Use):
                if sid is SceneId.AuntsBathroom and obj(AuntsBathroomObject) is AuntsBathroomObject.Toilet \
                        and not env & 0x0040:
                    self.text(T("inv.travel_and_repair.damit_waere_die_verstopfung", "Damit wäre die Verstopfung beseitigt."))
                    self._state.environmental_task_flags |= 0x0040
                else:
                    self.text(M.InvalidAction)
            case (I.ChemicalDrainCleaner, V.Use):
                target = request.scene_object
                if sid is SceneId.AuntsBathroom and target is AuntsBathroomObject.Toilet:
                    self._interface.show_advice_text_pages(10, DRAIN_CLEANER_ADVICE)
                elif sid is SceneId.RuralDisposal and target is RuralDisposalObject.HazardousWasteContainer:
                    self.text(T("inv.travel_and_repair.eine_gute_entscheidung", "Eine gute Entscheidung."))
                    self._state.inventory.remove(I.ChemicalDrainCleaner)
                    self._interface.notify_inventory_changed()
                elif sid is SceneId.RuralDisposal and target is RuralDisposalObject.BulkyWastePile:
                    self._interface.show_advice_text_pages(10, HAZARDOUS_WASTE_ADVICE)
                else:
                    self.text(M.InvalidAction)
            case (I.PipeSeal, V.Use):
                if sid is SceneId.AuntsBathroom and obj(AuntsBathroomObject) is AuntsBathroomObject.Faucet \
                        and not env & 0x0080:
                    self.text(T("inv.travel_and_repair.wasser_marsch", "Wasser Marsch!"))
                    self._state.environmental_task_flags |= 0x0080
                else:
                    self.text(M.InvalidAction)
            case (I.ConstructionDocument, V.Examine):
                if sid is SceneId.ConstructionSite:
                    self.text(M.NothingSpecial)
                else:
                    self._continuation = "document"
                    self._interface.show_modal_text(31, CONSTRUCTION_DOCUMENT_TEXT)
            case _:
                self.text(M.InvalidAction)
        return None


# --------------------------------------------------------------------------- waste items
REFRIGERATOR_ADVICE = Block("inv.refrigerator_advice", [
    [
        UBA,
        ("Gebrauchte Kühlschränke enthalten die umweltschädlichen", 15),
        ("FCKW (Fluorchlorkohlenwasserstoffe), die sowohl das", 25),
        ("Klima verändern als auch die Ozonschicht zerstören. Die", 35),
        ("meisten FCKW stecken übrigens im Isoliermaterial und", 45),
        ("nicht im Kühlaggregat. Gebrauchte Kühlschränke gehören", 55),
    ],
    [("zwecks Entsorgung zur Sondermüllsammlung.", 5)],
])
BULKY_WASTE_ADVICE = Block("inv.bulky_waste_advice", [UBA, ("Diese Art von Abfall gehört auf den Sperrmüll.", 15)])

_BULKY = RuralDisposalObject.BulkyWastePile
_HAZARD = RuralDisposalObject.HazardousWasteContainer
WASTE_TABLE = {
    I.WashingMachine: (_BULKY, 0, "hazardous"),
    I.Dresser: (_BULKY, 1, "bulky"),
    I.Refrigerator: (_HAZARD, 2, "refrigerator"),
    I.PaintRemnants: (_HAZARD, 3, "hazardous"),
    I.ExpiredMedicines: (_HAZARD, 4, "hazardous"),
    I.Pesticide: (_HAZARD, 5, "hazardous"),
}


class WasteInventoryActions(_Base):
    def dispatch(self, item, request):
        if request.verb is V.Examine:
            self.text(M.NothingSpecial)
            return
        if request.verb is not V.Use or item not in WASTE_TABLE:
            self.text(M.InvalidAction)
            return
        success_object, task_bit, advice = WASTE_TABLE[item]
        target = request.scene_object
        if self._scene_id is SceneId.RuralDisposal and target is success_object:
            self.text(T("inv.waste.eine_gute_entscheidung", "Eine gute Entscheidung."))
            self._state.inventory.remove(item)
            self._interface.notify_inventory_changed()
            self._state.environmental_task_flags |= 1 << task_bit
        elif (self._scene_id is SceneId.RuralDisposal and target in (_BULKY, _HAZARD)) or \
                (self._scene_id is SceneId.Backyard and target is BackyardObject.TrashCan):
            if advice == "bulky":
                self._interface.show_advice_text(10, BULKY_WASTE_ADVICE)
            else:
                self._interface.show_advice_text_pages(
                    10, REFRIGERATOR_ADVICE if advice == "refrigerator" else HAZARDOUS_WASTE_ADVICE)
        else:
            self.text(M.InvalidAction)


# --------------------------------------------------------------------------- router
CORE_ITEMS = (I.LolitaNote, I.BankAuthorization, I.LockerKey, I.TwoKeys, I.CopyPaper, I.BankAuthorizationCopy,
              I.Money, I.Change, I.CourierNote, I.Bicycle)
HOUSEHOLD_ITEMS = BAGS + (I.HouseKey, I.LightBulb, I.EnergySavingBulb, I.StainRemover, I.HomeRemedy)
TRAVEL_ITEMS = (I.TrainTicket, I.CassettePlayer, I.Batteries, I.BatteryCharger, I.Shovel, I.DrainSnake,
                I.ChemicalDrainCleaner, I.PipeSeal, I.ConstructionDocument)
WASTE_ITEMS = (I.WashingMachine, I.Dresser, I.Refrigerator, I.PaintRemnants, I.Solvent, I.ExpiredMedicines,
               I.UsedBatteries, I.Pesticide)


class InventoryActions:
    def __init__(self, scene_id, state, game_interface, overlays, modal_scene):
        self._core = CoreInventoryActions(scene_id, state, game_interface, overlays, modal_scene)
        self._household = HouseholdInventoryActions(scene_id, state, game_interface, overlays)
        self._travel = TravelAndRepairInventoryActions(scene_id, state, game_interface, overlays)
        self._waste = WasteInventoryActions(scene_id, state, game_interface)
        self._interface = game_interface
        self._modal_owner = None

    def complete_modal(self, selected):
        if self._modal_owner == "core":
            destination = self._core.complete_modal(selected)
        elif self._modal_owner == "travel":
            destination = self._travel.complete_modal(selected)
        else:
            destination = None
        if not self._interface.is_modal_visible:
            self._modal_owner = None
        return destination

    def dispatch(self, item, request):
        self._modal_owner = None
        destination = None
        if item in CORE_ITEMS:
            destination = self._core.dispatch(item, request)
            if self._interface.is_modal_visible:
                self._modal_owner = "core"
        elif item in HOUSEHOLD_ITEMS:
            self._household.dispatch(item, request)
        elif item in TRAVEL_ITEMS:
            destination = self._travel.dispatch(item, request)
            if self._interface.is_modal_visible:
                self._modal_owner = "travel"
        elif item in WASTE_ITEMS:
            self._waste.dispatch(item, request)
        else:
            self._interface.set_command_text(M.InvalidAction)
        return destination
