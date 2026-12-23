"""City locations: passage, supermarket, car dealership, bank, travel agency and train station."""
from __future__ import annotations

from ....i18n import Block, T

from ..ids import (BankObject, CarDealershipObject, CityCenterObject, InventoryItemId, SupermarketObject,
                   TrainStationObject, TravelAgencyExteriorObject, TravelAgencyObject)
from .base import I, M, SceneActions, SceneId, V

UBA = ("Das Umweltbundesamt meint:", 5)


# --------------------------------------------------------------------------- city centre
TRANSIT_ADVICE = Block("city.transit_advice", [
    UBA,
    ("Noch umweltfreundlicher geht es mit öffentlichen", 15),
    ("Verkehrsmitteln.", 25),
    ("Am besten und billigsten mit der Umweltkarte.", 35),
])


class CityCenterActions(SceneActions):
    SCENE = SceneId.CityCenter

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        C = CityCenterObject
        match (o, v):
            case (C.PartyServicePoster, V.Examine):
                self.text(T("city.city_center.der_party_service_liefert", "Der Party-Service liefert frei Haus - 4023943"))
            case (C.PartyServicePoster, V.Take):
                self._tear_phone_number()
            case (C.SupermarketEntrance, V.Examine):
                self.text(T("city.city_center.drinnen_ist_nicht_viel", "Drinnen ist nicht viel los."))
            case (C.SupermarketEntrance, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    if self._state.shopping_bag_fill_level == 5:
                        self.text(T("city.city_center.deine_einkaeufe_hast_du", "Deine Einkäufe hast du schon erledigt."))
                    else:
                        return SceneId.Supermarket
            case (C.SupermarketEntrance, V.Open):
                self._set_supermarket_door(True)
            case (C.SupermarketEntrance, V.Close):
                self._set_supermarket_door(False)
            case (C.BankEntrance, V.Examine):
                self.text(T("city.city_center.so_sicher_wie_die", "So sicher wie die Bank von England."))
            case (C.BankEntrance, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0004:
                    return SceneId.Bank
            case (C.BankEntrance, V.Open):
                self._set_bank_door(True)
            case (C.BankEntrance, V.Close):
                self._set_bank_door(False)
            case (C.Taxi, V.Examine) | (C.Subway, V.Examine) | (C.Beggar, V.Examine):
                self.text(M.NothingSpecial)
            case (C.Taxi, V.Use):
                self._interface.show_advice_text(10, TRANSIT_ADVICE)
            case (C.CarDealershipEntrance, V.Examine):
                self.text(T("city.city_center.den_laden_sollte_ich", "Den Laden sollte ich mir näher ansehen."))
            case (C.CarDealershipEntrance, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0010:
                    return SceneId.CarDealership
            case (C.CarDealershipEntrance, V.Open):
                self._set_car_dealership_door(True)
            case (C.CarDealershipEntrance, V.Close):
                self._set_car_dealership_door(False)
            case (C.PublicTelephone, V.Examine):
                self.text(T("city.city_center.ein_oeffentlicher_muenzfernsprecher", "Ein öffentlicher Münzfernsprecher."))
            case (C.PublicTelephone, V.Use):
                self.text(T("city.city_center.du_solltest_einen_anderen", "Du solltest einen anderen Weg versuchen.") if self._state.phone_coin_inserted
                          else T("city.city_center.bitte_30_pfennig_einwerfen", "Bitte 30 Pfennig einwerfen."))
            case (C.Subway, V.Use | V.GoTo):
                return SceneId.HouseExterior
            case (C.Beggar, V.Talk):
                self.text(T("city.city_center.haste_mal_eine_mark", "Haste mal eine Mark?  Bin Student."))
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None

    def _tear_phone_number(self):
        if self.has(I.CourierNote):
            return
        self.give_item(I.CourierNote, M.Success)
        poster_bit = 7 if self.overlay_mask() & 0x0001 else 6
        self.set_overlay_bits(1 << poster_bit)

    def _set_supermarket_door(self, open_door: bool):
        if open_door:
            self.update_transition(SceneId.CityCenter, set_bits=0x0002)
            self.set_overlay_pair(0, 1)
            if self.overlay_mask() & 0x0040:
                self.set_overlay_pair(7, 6)
        else:
            self.update_transition(SceneId.CityCenter, and_mask=0xFFFD)
            self.set_overlay_pair(1, 0)
            if self.overlay_mask() & 0x0080:
                self.set_overlay_pair(6, 7)

    def _set_bank_door(self, open_door: bool):
        if open_door:
            self.update_transition(SceneId.Bank, set_bits=0x0001)
            self.update_transition(SceneId.CityCenter, set_bits=0x0004)
            self.set_overlay_pair(2, 3)
        else:
            self.update_transition(SceneId.Bank, and_mask=0xFFFE)
            self.update_transition(SceneId.CityCenter, and_mask=0xFFFB)
            self.set_overlay_pair(3, 2)

    def _set_car_dealership_door(self, open_door: bool):
        if open_door:
            self.update_transition(SceneId.CarDealership, set_bits=0x0001)
            self.update_transition(SceneId.CityCenter, set_bits=0x0010)
            self.set_overlay_pair(4, 5)
        else:
            self.update_transition(SceneId.CarDealership, and_mask=0xFFFE)
            self.update_transition(SceneId.CityCenter, and_mask=0xFFEF)
            self.set_overlay_pair(5, 4)


# --------------------------------------------------------------------------- supermarket
SHOPPING_BAG_OPTIONS = [T("city.shopping_bag_options.0", "Eine preiswerte Plastiktüte dürfte wohl ausreichen."),
                        T("city.shopping_bag_options.1", "Ich nehme lieber die umweltfreundliche Mehrwegtasche.")]
DISPOSABLE_TABLEWARE_OPTIONS = [T("city.disposable_tableware_options.0", "..damit spare ich mir das lästige Abwaschen"),
                                T("city.disposable_tableware_options.1", "..ich nehme wohl besser normales Mehrweggeschirr")]
FRESH_PRODUCE_OPTIONS = [T("city.fresh_produce_options.0", "Ich hätte gerne etwas von diesem eingeschweissten Obst"),
                         T("city.fresh_produce_options.1", "Geben Sie mir bitte ein paar von den losen Birnen"),
                         T("city.fresh_produce_options.2", "Konservendosen genügen mir völlig")]
MEAT_AND_CHEESE_OPTIONS = [T("city.meat_and_cheese_options.0", "Nein, ich möchte lieber diese abgepackte Wurst"),
                           T("city.meat_and_cheese_options.1", "Gut, dann geben Sie mir etwas von diesem frischen Käse")]
FROG_LEG_OPTIONS = [T("city.frog_leg_options.0", "Eine echte Delikatesse"), T("city.frog_leg_options.1", "Darauf können wir sehr gut verzichten")]
REUSABLE_BAG_ADVICE = Block("city.reusable_bag_advice", [
    UBA,
    ("Die Einkaufstasche, das -Netz, der Korb oder für den", 15),
    ("grösseren Einkauf die praktische Faltkiste sorgen dafür,", 25),
    ("dass man keinen unnötigen Verpackungsabfall nach Hause", 35),
    ("schleppen muss.", 45),
])
DISPOSABLE_PRODUCTS_ADVICE = Block("city.disposable_products_advice", [
    UBA,
    ("Einwegverpackungen wie auch Einwegprodukte sollte man", 15),
    ("meiden, da diese Artikel unnötig unseren Müllberg", 25),
    ("vergrössern, wichtige Rohstoffe verschwenden und die", 35),
    ("Umwelt belasten.", 45),
])
FRESH_FOOD_ADVICE = Block("city.fresh_food_advice", [
    UBA,
    ("Frische Lebensmittel vom Marktstand oder der Kauf-", 15),
    ("mannstheke schmecken in der Regel besser als", 25),
    ("abgepackte oder konservierte Ware. Ausserdem entfällt", 35),
    ("hier das aufwendige, teuere und umweltbelastende", 45),
    ("Verpackungsmaterial.", 55),
])
FROG_LEG_ADVICE = Block("city.frog_leg_advice", [
    [
        UBA,
        ("Froschschenkel gehören an Frösche und nicht auf den", 15),
        ("Teller. Diese sogenannte Delikatesse hat meist eine", 25),
        ("besonders grausame Geschichte: Bei lebendigem Leib", 35),
        ("werden den Fröschen die Beine herausgerissen.", 45),
        ("Die Tiere verenden qualvoll.", 55),
    ],
    [
        ("Der massenhafte Froschfang stört ausserdem das öko-", 5),
        ("logische Gleichgewicht in den betroffenen Gegenden", 15),
        ("Asiens. Auch andere sogenannte Delikatessen wie zum", 25),
        ("Beispiel Gänse-Stopfleber oder Schildkrötensuppe sind", 35),
        ("nicht die richtige Speise für Umwelt- und Naturschützer.", 45),
    ],
])


class SupermarketActions(SceneActions):
    SCENE = SceneId.Supermarket

    def __init__(self, state, game_interface):
        super().__init__(state, game_interface)
        self._pending = None

    def complete_modal(self, selected):
        choice, self._pending = self._pending, None
        if choice == "bag":
            if selected == 0:
                self._interface.show_advice_text(10, REUSABLE_BAG_ADVICE)
            elif selected == 1:
                self.give_item(I.EmptyShoppingBag)
                self._state.shopping_bag_fill_level = 1
                self._state.shop_progress_flags = 0x0001
                self.text(M.Success)
        elif choice == "tableware":
            if selected == 0:
                self._interface.show_advice_text(10, DISPOSABLE_PRODUCTS_ADVICE)
            elif selected == 1:
                self._complete_bag_purchase(2)
        elif choice == "produce":
            if selected == 1:
                self._complete_bag_purchase(4)
            elif selected >= 0:
                self._interface.show_advice_text(10, FRESH_FOOD_ADVICE)
        elif choice == "meat":
            if selected == 0:
                self._interface.show_advice_text(10, FRESH_FOOD_ADVICE)
            elif selected == 1:
                self._complete_bag_purchase(3)
        elif choice == "frog":
            if selected == 0:
                self._interface.show_advice_text_pages(10, FROG_LEG_ADVICE)
        return None

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        S = SupermarketObject
        if v is V.Examine and o is not None:
            self.text(M.NothingSpecial)
            return None
        if v is V.Take:
            handler = {
                S.ReusableBottles: self._begin_reusable_bottles,
                S.DisposableCans: lambda: self._interface.show_advice_text(10, DISPOSABLE_PRODUCTS_ADVICE),
                S.Tableware: self._begin_tableware,
                S.ShoppingBag: self._begin_shopping_bag,
                S.Produce: self._begin_produce,
                S.MeatAndCheese: self._begin_meat_and_cheese,
                S.Delicacies: self._begin_frog_legs,
            }.get(o)
            if handler is not None:
                handler()
                return None
        if o is S.Exit and v in (V.Use, V.GoTo):
            return self._leave()
        if v is V.GoTo:
            return None
        self.text(M.InvalidAction)
        return None

    def _begin_shopping_bag(self):
        if not self.has(I.Money):
            self.text(M.InsufficientFunds)
        elif self._state.shopping_bag_fill_level != 0:
            self.text(T("city.supermarket.du_bekommst_dafuer_keinen_2", "Du bekommst dafür keinen Mengenrabatt."))
        else:
            self._pending = "bag"
            self._interface.show_modal_options(T("city.supermarket.hmmm", "Hmmm."), SHOPPING_BAG_OPTIONS)

    def _begin_reusable_bottles(self):
        if self._require_bag_and_new_product(1):
            self._complete_bag_purchase(1)

    def _begin_tableware(self):
        if self._require_bag_and_new_product(2):
            self._pending = "tableware"
            self._interface.show_modal_options(T("city.supermarket.hmmm_einweg_campinggeschirr", "Hmmm. Einweg-Campinggeschirr..."), DISPOSABLE_TABLEWARE_OPTIONS)

    def _begin_produce(self):
        if self._require_bag_and_new_product(4):
            self._pending = "produce"
            self._interface.show_modal_options(T("city.supermarket.womit_kann_ich_ihnen", "Womit kann ich Ihnen dienen? "), FRESH_PRODUCE_OPTIONS)

    def _begin_meat_and_cheese(self):
        if self._require_bag_and_new_product(3):
            self._pending = "meat"
            self._interface.show_modal_options(T("city.supermarket.wir_haben_heute_frische", "Wir haben heute frische Ware hereinbekommen."),
                                               MEAT_AND_CHEESE_OPTIONS)

    def _begin_frog_legs(self):
        if not self._state.shop_progress_flags & 0x0001:
            self.text(T("city.supermarket.bitte_erst_eine_tragetasche_2", "Bitte erst eine Tragetasche nehmen."))
            return
        self._pending = "frog"
        self._interface.show_modal_options(T("city.supermarket.froschschenkel_gibt_es_heute", "Froschschenkel gibt es heute im Sonderangebot."), FROG_LEG_OPTIONS)

    def _require_bag_and_new_product(self, bit: int) -> bool:
        if not self._state.shop_progress_flags & 0x0001:
            self.text(T("city.supermarket.bitte_erst_eine_tragetasche", "Bitte erst eine Tragetasche nehmen."))
            return False
        if self._state.shop_progress_flags & (1 << bit):
            self.text(T("city.supermarket.du_bekommst_dafuer_keinen", "Du bekommst dafür keinen Mengenrabatt."))
            return False
        return True

    def _complete_bag_purchase(self, bit: int):
        s = self._state
        s.shop_progress_flags |= 1 << bit
        s.shopping_bag_fill_level += 1
        removed = InventoryItemId(I.EmptyShoppingBag.value + s.shopping_bag_fill_level - 2)
        s.inventory.remove(removed)
        s.inventory.add(InventoryItemId(removed.value + 1))
        self._interface.notify_inventory_changed()
        self.text(M.Success)

    def _leave(self):
        s = self._state
        if (s.shop_progress_flags & 0x0001) and not (s.shop_progress_flags & 0x0020):
            self.text(T("city.supermarket.hast_du_auch_bestimmt", "Hast Du auch bestimmt nichts vergessen? ") if s.shopping_bag_fill_level == 1
                      else T("city.supermarket.ladendiebstahl_lohnt_sich_nicht", "Ladendiebstahl lohnt sich nicht!"))
            return None
        if s.shop_progress_flags & 0x0001:
            s.story_progress_flags |= 0x0004
        s.player_x, s.player_y = 80, 70
        return SceneId.CityCenter


# --------------------------------------------------------------------------- car dealership
PURCHASE_OPTIONS = [T("city.purchase_options.0", "Ich möchte den roten Sportwagen kaufen"),
                    T("city.purchase_options.1", "Ich habe mich für diesen Kleinwagen entschieden"),
                    T("city.purchase_options.2", "Ich hätte gern dieses umweltfreundliche Fahrrad")]
BICYCLE_ADVICE = Block("city.bicycle_advice", [
    [
        UBA,
        ("Fahrräder sind ideale Verkehrsmittel, besonders wenn", 15),
        ("kürzere Wege bewältigt werden sollen. Ausgestattet mit", 25),
        ("Fahrradtasche oder Einkaufskorb sind sie sogar kleine", 35),
        ("Transporter. Ausserdem belebt tägliches Pedaltreten", 45),
        ("nicht nur den eigenen Körper sondern auch die Umwelt -", 55),
    ],
    [("die bekommt nämlich keine Schadstoffe oder Lärm ab.", 5)],
])
CAR_ADVICE = Block("city.car_advice", [
    [
        UBA,
        ("Umweltfreundliche Kraftfahrzeuge gibt es nicht: Jedes", 15),
        ("Kraftfahrzeug verursacht Abgase, Lärm und Abfälle,", 25),
        ("verbraucht Rohstoffe und ist eine potentielle Gefahr", 35),
        ("für Leib und Leben anderer Verkehrsteilnehmer. Wenn", 45),
        ("es trotzdem ein Auto sein soll, dann nur eins mit", 55),
    ],
    [
        ("3-Wege-Katalysator nach US-Norm, geringem Benzin-", 5),
        ("verbrauch (um die 6 Liter/100km) und geringen", 15),
        ("Geräuschwerten. Noch besser ist jedoch ein Fahrrad.", 25),
    ],
])


class CarDealershipActions(SceneActions):
    SCENE = SceneId.CarDealership

    def __init__(self, state, game_interface, overlays):
        super().__init__(state, game_interface, overlays)
        self._choice_pending = False

    def complete_modal(self, selected):
        if not self._choice_pending:
            return None
        self._choice_pending = False
        if selected == 2:
            self.give_item(I.Bicycle, T("city.car_dealership.das_ist_eigentlich_nur", "Das ist eigentlich nur Dekoration, aber na gut."))
        elif selected == 1:
            self._interface.show_advice_text_pages(10, CAR_ADVICE)
        elif selected == 0:
            self._interface.show_advice_text_pages(10, BICYCLE_ADVICE)
        return None

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        C = CarDealershipObject
        match (o, v):
            case (C.Exit, V.Examine) | (C.Salesman, V.Examine):
                self.text(M.NothingSpecial)
            case (C.Exit, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    self._state.player_x, self._state.player_y = 450, 60
                    return SceneId.CityCenter
            case (C.Exit, V.Open):
                self.update_transition(SceneId.CarDealership, set_bits=0x0002)
                self.set_overlay_pair(0, 1)
            case (C.Exit, V.Close):
                self.update_transition(SceneId.CarDealership, and_mask=0xFFFD)
                self.set_overlay_pair(1, 0)
            case (C.Bicycle, V.Examine):
                self.text(T("city.car_dealership.die_anstrengende_art_der", "Die anstrengende Art der Fortbewegung."))
            case (C.SportsCar, V.Examine):
                self.text(T("city.car_dealership.wow", "Wow!"))
            case (C.Salesman, V.Talk):
                if not self.has(I.Money):
                    self.text(M.InsufficientFunds)
                elif self.has(I.Bicycle):
                    self.text(T("city.car_dealership.mit_ihnen_kann_man", "Mit Ihnen kann man ja doch keine Geschäfte machen."))
                else:
                    self._choice_pending = True
                    self._interface.show_modal_options(T("city.car_dealership.guten_tag_mein_herr", "Guten Tag, mein Herr. Was kann ich für Sie tun? "),
                                                       PURCHASE_OPTIONS)
            case (C.CompactCar, V.Examine):
                self.text(T("city.car_dealership.mit_3_wege_katalysator", "Mit 3-Wege-Katalysator."))
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


# --------------------------------------------------------------------------- bank
RECYCLED_PAPER_ADVICE = Block("city.recycled_paper_advice", [
    [
        UBA,
        ("Als wirklich umweltschonend kann nur ein Papier", 15),
        ("aus 100 Prozent Altpapier bezeichnet werden.", 25),
        ("Man erkennt es an seiner leicht grauen Farbe.", 35),
        ("Ein solches Papier eignet sich fast für jeden Zweck:", 45),
        ("Als Kopierpapier, für Schulhefte, für Spiralblöcke,", 55),
    ],
    [
        ("für Zettelkästen, als Druckpapier... Wer ganz sicher", 5),
        ("gehen will, achtet auf Produkte mit dem Umweltzeichen,", 15),
        ("dem blauen Umweltengel.", 25),
        ("Die Bezeichnung 'chlorfrei gebleichtes Papier' besagt", 35),
        ("wenig über die Umweltfreundlichkeit des Papiers, da die", 45),
        ("meisten Papiere heute ohne Chlor gebleicht werden, aber", 55),
    ],
    [
        ("auch solche Papiere die Umwelt durch hohen Energie-", 5),
        ("und Holzverbrauch und die Verschmutzung", 15),
        ("der Gewässer belasten.", 25),
    ],
])


class BankActions(SceneActions):
    SCENE = SceneId.Bank

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        B = BankObject
        match (o, v):
            case (B.Exit, V.Examine) | (B.CashMachine, V.Examine) | (B.Clerk, V.Examine):
                self.text(M.NothingSpecial)
            case (B.Exit, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    self._state.player_x, self._state.player_y = 195, 55
                    return SceneId.CityCenter
            case (B.Exit, V.Open):
                self.set_overlay_pair(0, 1)
            case (B.Exit, V.Close):
                self.set_overlay_pair(1, 0)
            case (B.PollutingCopier, V.Examine):
                self.text(T("city.bank.das_ist_ein_stark", "Das ist ein stark umweltbelastender Kopierer."))
            case (B.EcoFriendlyCopier, V.Examine):
                self.text(T("city.bank.der_kopierer_ist_betriebsbereit", "Der Kopierer ist betriebsbereit.") if self._state.copier_paper_loaded
                          else T("city.bank.das_ist_ein_umweltschonender", "Das ist ein umweltschonender Kopierer."))
            case (B.Counter, V.Examine):
                self.text(T("city.bank.der_schalter_ist_zur", "Der Schalter ist zur Zeit nicht besetzt."))
            case (B.Clerk, V.Talk):
                self.text(T("city.bank.ich_weiss_auch_nicht", "Ich weiss auch nicht, wo der zweite Schlüssel ist."))
            case (B.BleachedCopyPaper, V.Examine):
                self.text(T("city.bank.das_papier_ist_weiss", "Das Papier ist weiss und chlorfrei gebleicht."))
            case (B.BleachedCopyPaper, V.Take):
                self._interface.show_advice_text_pages(10, RECYCLED_PAPER_ADVICE)
            case (B.RecycledCopyPaper, V.Examine):
                self.text(T("city.bank.das_papier_besteht_zu", "Das Papier besteht zu 100 Prozent aus Altpapier."))
            case (B.RecycledCopyPaper, V.Take):
                if not self.has(I.CopyPaper):
                    self.give_item(I.CopyPaper, M.Success)
            case (B.CabinetA, V.Examine):
                self._examine_cabinet(4)
            case (B.CabinetA, V.Open):
                self._set_cabinet(True, B.BleachedCopyPaper, 4, 5)
            case (B.CabinetA, V.Close):
                self._set_cabinet(False, B.BleachedCopyPaper, 4, 5)
            case (B.Locker, V.Examine):
                if (self.overlay_mask() & 0x0040) and not self.has(I.ConstructionDocument):
                    self.give_item(I.ConstructionDocument, T("city.bank.in_dem_fach_findest", "In dem Fach findest Du ein Dokument."))
            case (B.Locker, V.Open):
                self.text(T("city.bank.alle_deine_versuche_bleiben", "Alle Deine Versuche bleiben erfolglos."))
            case (B.Locker, V.Close):
                self.set_overlay_pair(7, 6)
                self.update_enabled(clear_bits=1 << 11)
            case (B.CabinetB, V.Examine):
                self._examine_cabinet(2)
            case (B.CabinetB, V.Open):
                self._set_cabinet(True, B.RecycledCopyPaper, 2, 3)
            case (B.CabinetB, V.Close):
                self._set_cabinet(False, B.RecycledCopyPaper, 2, 3)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None

    def _examine_cabinet(self, open_bit: int):
        self.text(T("city.bank.du_siehst_einen_stapel", "Du siehst einen Stapel Kopierpapier.") if self.overlay_mask() & (1 << open_bit)
                  else M.NothingSpecial)

    def _set_cabinet(self, open_cabinet: bool, paper_object, open_bit: int, closed_bit: int):
        bit = 1 << paper_object.value
        if open_cabinet:
            self.update_enabled(set_bits=bit)
            self.set_overlay_pair(open_bit, closed_bit)
        else:
            self.update_enabled(clear_bits=bit)
            self.set_overlay_pair(closed_bit, open_bit)


# --------------------------------------------------------------------------- travel agency
TICKET_OPTIONS = [T("city.ticket_options.0", "Geben Sie mir bitte ein Bahnticket nach Dödenstedt"),
                  T("city.ticket_options.1", "Ich nehme das nächste Flugzeug Richtung Dödenstedt")]
FLIGHT_ADVICE = Block("city.flight_advice", [
    [
        UBA,
        ("Flugzeuge verbrauchen auf kurzen Strecken im Vergleich", 15),
        ("zu anderen Verkehrsmitteln übermässig viel Energie.", 25),
        ("Ausserdem belasten Flugzeuge mit ihrem Lärm bei Start", 35),
        ("und Landung die Anwohner der Flughäfen und tragen mit", 45),
        ("ihren Abgasen zur Umweltzerstörung bei. Auf Inlands-", 55),
    ],
    [("strecken benutzt man deshalb besser die Eisenbahn.", 5)],
])


class TravelAgencyExteriorActions(SceneActions):
    SCENE = SceneId.TravelAgencyExterior

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        O = TravelAgencyExteriorObject
        match (o, v):
            case (_, V.Examine) if o is not None:
                self.text(M.NothingSpecial)
            case (O.Entrance, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    return SceneId.TravelAgency
            case (O.Entrance, V.Open):
                self.set_overlay_pair(0, 1)
            case (O.Entrance, V.Close):
                self.set_overlay_pair(1, 0)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


class TravelAgencyActions(SceneActions):
    SCENE = SceneId.TravelAgency

    def __init__(self, state, game_interface, overlays):
        super().__init__(state, game_interface, overlays)
        self._choice_pending = False

    def complete_modal(self, selected):
        if not self._choice_pending:
            return None
        self._choice_pending = False
        if selected == 0:
            self.give_item(I.TrainTicket, T("city.travel_agency.ich_wuensche_ihnen_eine", "Ich wünsche Ihnen eine gute Reise."))
        elif selected == 1:
            self._interface.show_advice_text_pages(10, FLIGHT_ADVICE)
        return None

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        O = TravelAgencyObject
        match (o, v):
            case (O.Clerk, V.Examine) | (O.Exit, V.Examine):
                self.text(M.NothingSpecial)
            case (O.Clerk, V.Talk):
                if self.has(I.TrainTicket):
                    self.text(T("city.travel_agency.heute_abend_bin_ich", "Heute Abend bin ich leider schon verabredet."))
                else:
                    self._choice_pending = True
                    self._interface.show_modal_options(T("city.travel_agency.guten_tag_mein_herr", "Guten Tag mein Herr. Was wünschen Sie? "), TICKET_OPTIONS)
            case (O.CruiseOffers, V.Examine):
                self.text(T("city.travel_agency.wow_eine_kreuzfahrt_ins", "Wow! Eine Kreuzfahrt ins Bermuda-Dreieck"))
            case (O.ExpeditionOffers, V.Examine):
                self.text(T("city.travel_agency.hmmm_mit_reinhold_messner", "Hmmm. Mit Reinhold Messner auf den Spuren des Yeti."))
            case (O.Exit, V.Use | V.GoTo):
                if self.overlay_mask() & 0x0001:
                    return SceneId.TravelAgencyExterior
            case (O.Exit, V.Open):
                self.set_overlay_pair(0, 1)
            case (O.Exit, V.Close):
                self.set_overlay_pair(1, 0)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None


# --------------------------------------------------------------------------- train station
MUSIC_OPTIONS = [T("city.music_options.0", "einen Cassettenspieler mit Akkus und Ladegerät oder"),
                 T("city.music_options.1", "ein Radio mit ganz langlebigen Cadmium-Batterien")]
BATTERY_ADVICE = Block("city.battery_advice", [
    [
        UBA,
        ("Batterien sind die teuerste Art der Stromversorgung.", 15),
        ("Besser sind Akkus, da diese mehrere hundert Mal auf-", 25),
        ("geladen werden können. Wenn allerdings Batterien, dann", 35),
        ("solche ohne Schwermetalle (insbesondere Quecksilber).", 45),
        ("Unbrauchbar gewordene Akkus UND Batterien sind Sonder-", 55),
    ],
    [
        ("müll. Sie gehören entweder zum Händler zurück oder in", 5),
        ("die Sondermüllsammlung.", 15),
    ],
])


class TrainStationActions(SceneActions):
    SCENE = SceneId.TrainStation

    def __init__(self, state, game_interface, overlays):
        super().__init__(state, game_interface, overlays)
        self._choice_pending = False

    def complete_modal(self, selected):
        if not self._choice_pending:
            return None
        self._choice_pending = False
        if selected == 0:
            self.give_item(I.CassettePlayer, T("city.train_station.hier_bitte", "Hier, bitte."))
        elif selected == 1:
            self._interface.show_advice_text_pages(10, BATTERY_ADVICE)
        return None

    def dispatch(self, request):
        o, v = request.scene_object, request.verb
        O = TrainStationObject
        match (o, v):
            case (O.Conductor, V.Examine):
                self.text(T("city.train_station.ein_gewoehnlicher_bundesbahn_schaffn", "Ein gewöhnlicher Bundesbahn-Schaffner."))
            case (O.Conductor, V.Talk):
                self.text(T("city.train_station.ihre_fahrkarte_bitte", "Ihre Fahrkarte bitte!"))
            case (O.MusicSeller, V.Examine):
                self.text(T("city.train_station.aha_ein_zombie", "Aha. Ein Zombie."))
            case (O.MusicSeller, V.Talk):
                if self.has(I.CassettePlayer):
                    self.text(T("city.train_station.tschub_tchubidudei_dum_dudeldidei", "Tschub....tchubidudei...dum....dudeldidei...."))
                else:
                    self._choice_pending = True
                    self._interface.show_modal_options(T("city.train_station.moechtest_du", "Möchtest Du....."), MUSIC_OPTIONS)
            case (O.TrashBin, V.Examine):
                self.text(T("city.train_station.du_siehst_massenhaft_hamburger", "Du siehst massenhaft Hamburger-Verpackungen."))
            case (O.MusicShop, V.Examine):
                self.text(T("city.train_station.der_beste_sound_in", "Der beste Sound in dieser Stadt!"))
            case (O.SodaCan, V.Examine):
                self.text(T("city.train_station.die_achtlose_tat_eines", "Die achtlose Tat eines Umweltsünders."))
            case (O.SodaCan, V.Take):
                self.update_enabled(clear_bits=0x0010)
                self.set_overlay_bits(0x0001)
            case (O.Timetable, V.Examine):
                self.text(T("city.train_station.der_zug_faehrt_in", "Der Zug fährt in wenigen Minuten."))
            case (O.Exit, V.Examine):
                self.text(M.NothingSpecial)
            case (_, V.GoTo) if o is not None:
                pass
            case _:
                self.text(M.InvalidAction)
        return None
