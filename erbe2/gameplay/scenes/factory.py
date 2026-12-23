"""Creates the interactive sequence and action dispatcher for each scene."""
from __future__ import annotations

from . import catalog
from .actions.city import (BankActions, CarDealershipActions, CityCenterActions, SupermarketActions,
                           TrainStationActions, TravelAgencyActions, TravelAgencyExteriorActions)
from .actions.home import ApartmentActions, BathroomActions, HouseExteriorActions
from .actions.rural import (AuntLivingRoomActions, AuntsBathroomActions, BackyardActions, ConstructionSiteActions,
                            RuralDisposalActions, WasteStorageActions)
from .ids import SceneId
from .runtime import InteractiveSceneSequence

# Each factory receives (state, interface, overlays, animations, palette, modal_scene).
ACTION_FACTORIES = {
    SceneId.CityCenter: lambda s, i, o, a, p, m: CityCenterActions(s, i, o),
    SceneId.Supermarket: lambda s, i, o, a, p, m: SupermarketActions(s, i),
    SceneId.CarDealership: lambda s, i, o, a, p, m: CarDealershipActions(s, i, o),
    SceneId.Bank: lambda s, i, o, a, p, m: BankActions(s, i, o),
    SceneId.HouseExterior: lambda s, i, o, a, p, m: HouseExteriorActions(s, i, o),
    SceneId.Apartment: lambda s, i, o, a, p, m: ApartmentActions(s, i, o, m),
    SceneId.Bathroom: lambda s, i, o, a, p, m: BathroomActions(s, i, o, a, p),
    SceneId.TravelAgencyExterior: lambda s, i, o, a, p, m: TravelAgencyExteriorActions(s, i, o),
    SceneId.TravelAgency: lambda s, i, o, a, p, m: TravelAgencyActions(s, i, o),
    SceneId.TrainStation: lambda s, i, o, a, p, m: TrainStationActions(s, i, o),
    SceneId.RuralDisposal: lambda s, i, o, a, p, m: RuralDisposalActions(i),
    SceneId.Backyard: lambda s, i, o, a, p, m: BackyardActions(s, i, o),
    SceneId.AuntLivingRoom: lambda s, i, o, a, p, m: AuntLivingRoomActions(s, i, o),
    SceneId.AuntsBathroom: lambda s, i, o, a, p, m: AuntsBathroomActions(s, i, o),
    SceneId.WasteStorage: lambda s, i, o, a, p, m: WasteStorageActions(s, i, o),
    SceneId.ConstructionSite: lambda s, i, o, a, p, m: ConstructionSiteActions(s, i),
}


def load_scene(scene_id, picture_directory, font, state, audio) -> InteractiveSceneSequence:
    definition = catalog.get(scene_id)
    return InteractiveSceneSequence.load(definition, picture_directory, font, state, audio,
                                         ACTION_FACTORIES[scene_id])
