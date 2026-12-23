"""Scene and inventory identifiers. Members are plain Enums so ids of different scenes never compare equal."""
from enum import Enum


class SceneId(Enum):
    CityCenter = 0
    Supermarket = 1
    CarDealership = 2
    Bank = 3
    HouseExterior = 4
    Apartment = 5
    Bathroom = 6
    TravelAgencyExterior = 7
    TravelAgency = 8
    TrainStation = 9
    RuralDisposal = 10
    Backyard = 11
    AuntLivingRoom = 12
    AuntsBathroom = 13
    WasteStorage = 14
    ConstructionSite = 15


class CityCenterObject(Enum):
    PartyServicePoster = 0
    SupermarketEntrance = 1
    BankEntrance = 2
    Taxi = 3
    CarDealershipEntrance = 4
    PublicTelephone = 5
    Subway = 6
    Beggar = 7


class SupermarketObject(Enum):
    ReusableBottles = 0
    DisposableCans = 1
    Tableware = 2
    ShoppingBag = 3
    Produce = 4
    MeatAndCheese = 5
    Delicacies = 6
    Cashier = 7
    Exit = 8


class CarDealershipObject(Enum):
    Exit = 0
    Bicycle = 1
    SportsCar = 2
    Salesman = 3
    CompactCar = 4


class BankObject(Enum):
    Exit = 0
    CashMachine = 1
    PollutingCopier = 2
    EcoFriendlyCopier = 3
    Counter = 4
    Clerk = 5
    BleachedCopyPaper = 6
    RecycledCopyPaper = 7
    CabinetA = 8
    Locker = 9
    CabinetB = 10


class HouseExteriorObject(Enum):
    FrontDoor = 0
    Subway = 1
    GardenGnome = 2


class ApartmentObject(Enum):
    FrontDoor = 0
    BathroomDoor = 1
    Stain = 2
    LampCabinet = 3
    CleaningCabinet = 4


class BathroomObject(Enum):
    Door = 0
    Shower = 1
    Lamp = 2
    Bathtub = 3
    LightSwitch = 4


class TravelAgencyExteriorObject(Enum):
    Entrance = 0
    Street = 1
    FashionStore = 2


class TravelAgencyObject(Enum):
    Clerk = 0
    CruiseOffers = 1
    ExpeditionOffers = 2
    Exit = 3


class TrainStationObject(Enum):
    Conductor = 0
    MusicSeller = 1
    TrashBin = 2
    MusicShop = 3
    SodaCan = 4
    Timetable = 5
    Exit = 6


class RuralDisposalObject(Enum):
    CityTrain = 0
    Taxi = 1
    HayWagon = 2
    BulkyWastePile = 3
    HazardousWasteContainer = 4


class BackyardObject(Enum):
    ShedGate = 0
    Shovel = 1
    TrashCan = 2
    Path = 3
    Stairs = 4


class AuntLivingRoomObject(Enum):
    BathroomDoor = 0
    ExteriorDoor = 1
    Television = 2
    Aunt = 3


class AuntsBathroomObject(Enum):
    Faucet = 0
    PlumbingCabinet = 1
    Toilet = 2
    Door = 3
    DrainCleaner = 4


class WasteStorageObject(Enum):
    Door = 0
    WashingMachine = 1
    Dresser = 2
    Refrigerator = 3
    PaintRemnants = 4
    ExpiredMedicines = 5
    Pesticide = 6


class ConstructionSiteObject(Enum):
    Playground = 0
    Activist = 1
    Tree = 2
    Building = 3


class InventoryItemId(Enum):
    None_ = 0
    LolitaNote = 1
    BankAuthorization = 2
    LockerKey = 3
    TwoKeys = 4
    CopyPaper = 5
    BankAuthorizationCopy = 6
    Money = 7
    Change = 8
    CourierNote = 9
    Bicycle = 10
    EmptyShoppingBag = 11
    QuarterFullShoppingBag = 12
    HalfFullShoppingBag = 13
    NearlyFullShoppingBag = 14
    FullShoppingBag = 15
    HouseKey = 16
    LightBulb = 17
    EnergySavingBulb = 18
    StainRemover = 19
    HomeRemedy = 20
    TrainTicket = 21
    CassettePlayer = 22
    Batteries = 23
    BatteryCharger = 24
    Shovel = 25
    DrainSnake = 26
    ChemicalDrainCleaner = 27
    PipeSeal = 28
    ConstructionDocument = 29
    WashingMachine = 30
    Dresser = 31
    Refrigerator = 32
    PaintRemnants = 33
    Solvent = 34
    ExpiredMedicines = 35
    UsedBatteries = 36
    Pesticide = 37
    Unused38 = 38
    Unused39 = 39
