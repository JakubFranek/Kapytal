"""Names, categories and typical amounts used by the stress test data generator.
Category paths must exist in saved_data/demo_basic.json."""

from typing import NamedTuple


class CashFlow(NamedTuple):
    """A typical reason to pay or to receive money.

    Amounts have a log-normal distribution, 'median' is in EUR at current prices.
    Payees are 'merchants' (the most used first) and names made up from 'venues'."""

    category: str
    weight: float
    median: float
    spread: float
    merchants: tuple[str, ...] = ()
    venues: tuple[str, ...] = ()
    descriptions: tuple[str, ...] = ()
    split_category: str | None = None


GROCERIES = "Food and Drinks/Groceries"
GIFT = "Gift"

EXPENSES = (
    CashFlow(
        GROCERIES,
        26,
        24,
        0.7,
        ("Freshco", "Greenmart", "Penny Basket", "Corner Shop", "FarmBox"),
        ("Bakery", "Butcher", "Grocery", "Farm Shop", "Deli", "Market"),
        split_category="Drugstore goods/Hygiene",
    ),
    CashFlow(
        "Food and Drinks/Eating out",
        20,
        13,
        0.6,
        ("Canteen", "Burger Barn", "Noodle Box", "Pizza Presto"),
        ("Bistro", "Pizzeria", "Café", "Grill", "Sushi Bar", "Kitchen", "Trattoria"),
        ("lunch", "dinner", "coffee and cake", "lunch with colleagues", "takeaway"),
        split_category="Food and Drinks/Alcohol",
    ),
    CashFlow(
        "Food and Drinks/Alcohol",
        6,
        10,
        0.6,
        ("The Pub", "The Winery"),
        ("Pub", "Taproom", "Wine Bar", "Brewery"),
        ("beer", "beers after work", "wine", "cocktails"),
    ),
    CashFlow(
        "Transport/Public",
        7,
        3,
        0.6,
        ("City Transport", "Regional Buses"),
        descriptions=("ticket", "day pass", "metro tickets"),
    ),
    CashFlow(
        "Transport/Train",
        2,
        17,
        0.6,
        ("National Railways", "RedJet Trains"),
        descriptions=("train home", "train tickets", "weekend trip"),
    ),
    CashFlow(
        "Transport/Taxi",
        1.5,
        11,
        0.4,
        ("Hopp", "City Taxi"),
        descriptions=("ride home", "taxi to the airport"),
    ),
    CashFlow(
        "Transport/Car/Fuel",
        4,
        52,
        0.25,
        ("Petrolia", "OilStop"),
        ("Petrol Station",),
        ("full tank", "diesel"),
    ),
    CashFlow(
        "Transport/Car/Maintenance",
        0.6,
        110,
        0.8,
        ("AutoFix",),
        ("Car Service", "Tyres", "Car Wash"),
        ("oil change", "new tyres", "brakes", "car wash", "annual inspection"),
    ),
    CashFlow(
        "Drugstore goods/Hygiene",
        4,
        12,
        0.6,
        ("Rosebud Drugstore",),
        ("Drugstore",),
        ("shampoo, toothpaste", "detergent", "toilet paper"),
        split_category="Drugstore goods/Beauty",
    ),
    CashFlow(
        "Drugstore goods/Beauty",
        1,
        18,
        0.6,
        ("Rosebud Drugstore",),
        ("Perfumery", "Beauty Salon"),
        ("cosmetics", "perfume"),
    ),
    CashFlow(
        "Health/Medicine",
        2,
        11,
        0.6,
        ("Central Pharmacy",),
        ("Pharmacy",),
        ("cough syrup", "painkillers", "vitamins", "prescription"),
    ),
    CashFlow(
        "Health/Doctor",
        0.6,
        45,
        0.7,
        (),
        ("Dental Clinic", "Eye Clinic", "Clinic", "Physiotherapy"),
        ("dental hygiene", "check-up", "glasses", "physiotherapy"),
    ),
    CashFlow(
        "Clothes/Common",
        2.5,
        35,
        0.6,
        ("Threadly", "Cotton & Co", "Buyzone"),
        ("Boutique", "Fashion", "Outlet"),
        ("t-shirts", "jeans", "winter jacket", "socks", "shirt"),
        split_category="Clothes/Accessories",
    ),
    CashFlow(
        "Clothes/Shoes",
        0.8,
        70,
        0.4,
        ("Shoelocker",),
        ("Shoes",),
        ("new sneakers", "hiking boots", "sandals"),
    ),
    CashFlow(
        "Electronics",
        1.2,
        60,
        1.0,
        ("Buyzone", "Electro World"),
        ("Electronics", "Computers"),
        ("headphones", "phone case", "monitor", "keyboard", "USB cables", "lamp"),
    ),
    CashFlow(
        "Digital goods/Games",
        1,
        17,
        0.7,
        ("Vapor", "Epoch Games"),
        descriptions=("summer sale", "new release", "expansion pack"),
    ),
    CashFlow(
        "Digital goods/Software",
        0.5,
        20,
        0.7,
        ("App Bazaar", "Softly"),
        descriptions=("yearly licence", "app"),
    ),
    CashFlow(
        "Fun/Culture/Cinema",
        1.5,
        16,
        0.4,
        ("Cinema World",),
        ("Cinema",),
        ("movie night", "movie tickets", "movie and popcorn"),
    ),
    CashFlow(
        "Fun/Culture/Theatre",
        0.5,
        38,
        0.4,
        ("National Theatre",),
        ("Theatre", "Opera"),
        ("theatre tickets", "ballet", "premiere"),
    ),
    CashFlow(
        "Fun/Culture/Music",
        0.5,
        45,
        0.5,
        ("TicketStream",),
        ("Music Club", "Arena"),
        ("concert", "festival tickets"),
    ),
    CashFlow(
        "Fun/Culture/Museums, galleries",
        0.5,
        12,
        0.4,
        ("City Gallery",),
        ("Museum", "Gallery"),
        ("exhibition", "entrance fee"),
    ),
    CashFlow(
        "Fun/Reading",
        1.2,
        17,
        0.5,
        ("The Bookstore", "Buyzone"),
        ("Books", "Second-hand Books"),
        ("novel", "e-book", "comics", "magazine"),
    ),
    CashFlow(
        "Fun/Boardgames",
        0.4,
        33,
        0.4,
        ("Dice Tower Shop",),
        ("Games",),
        ("new boardgame", "boardgame expansion"),
    ),
    CashFlow(
        "Sports/Activities",
        2.5,
        10,
        0.5,
        ("Aquapark", "FitZone"),
        ("Gym", "Climbing Wall", "Tennis Club", "Pool"),
        ("swimming", "climbing", "badminton", "gym", "skating"),
    ),
    CashFlow(
        "Sports/Equipment",
        0.6,
        45,
        0.8,
        ("Sportathlon",),
        ("Sports", "Bikes"),
        ("running shoes", "bike parts", "climbing rope", "racket"),
    ),
    CashFlow(
        "Services/Hairdresser",
        1.2,
        17,
        0.5,
        ("Hairdresser",),
        ("Barber", "Hair Studio"),
        ("haircut",),
    ),
    CashFlow(
        "Services/Post",
        0.6,
        5,
        0.5,
        ("Post Office",),
        descriptions=("parcel", "stamps", "registered letter"),
    ),
    CashFlow(
        "Services/Finance",
        0.8,
        2,
        0.6,
        ("Alpha Bank", "Brookside Bank"),
        descriptions=("account fee", "commission fee", "currency conversion fee"),
    ),
    CashFlow(
        "Housing/Maintenance",
        1.5,
        32,
        1.0,
        ("HobbyHome", "Nordic Furniture"),
        ("Hardware Store", "Plumbing", "Furniture", "Garden Centre"),
        ("paint", "screws and tools", "new shelf", "plumber", "plants"),
    ),
    CashFlow(
        "Education/Courses",
        0.4,
        60,
        0.7,
        ("Studyon",),
        ("Language School", "Academy"),
        ("programming course", "language lessons", "workshop"),
    ),
    CashFlow(
        "Stationery",
        0.6,
        9,
        0.8,
        ("Paper Mill",),
        ("Stationery",),
        ("notebooks", "printer toner", "pens"),
    ),
    CashFlow(
        "Charity",
        0.5,
        18,
        0.6,
        ("Red Heart", "Animal Shelter"),
        ("Foundation",),
        ("monthly donation", "donation"),
    ),
    CashFlow(
        GIFT,
        1.4,
        28,
        0.7,
        ("Buyzone", "Toy Kingdom"),
        ("Gift Shop", "Flowers", "Toys", "Jewellery"),
        ("birthday gift", "flowers", "gift for mom", "gift for dad", "wedding gift"),
    ),
    CashFlow(
        "Other expenses",
        1,
        12,
        1.0,
        ("Buyzone",),
        ("Shop", "Kiosk"),
        ("no idea what this was", "lost bet", "fine"),
    ),
)

TRIP_EXPENSES = (
    CashFlow(
        "Food and Drinks/Eating out",
        38,
        19,
        0.6,
        ("restaurant",),
        ("Restaurant", "Taverna", "Café", "Bistro", "Street Food"),
        ("dinner", "lunch", "breakfast", "ice cream", "local specialities"),
        split_category="Food and Drinks/Alcohol",
    ),
    CashFlow(
        "Food and Drinks/Alcohol",
        10,
        11,
        0.5,
        ("pub",),
        ("Bar", "Beer Garden", "Rooftop Bar"),
        ("beer", "cocktails", "wine tasting"),
    ),
    CashFlow(
        GROCERIES,
        12,
        13,
        0.6,
        ("shop",),
        ("Minimarket", "Market Hall"),
        ("snacks and water", "breakfast"),
    ),
    CashFlow(
        "Fun/Culture/Sightseeing",
        14,
        17,
        0.6,
        ("tourist office",),
        ("Castle", "Tower", "Cathedral", "Boat Tours", "Walking Tours"),
        ("entrance fee", "guided tour", "boat trip"),
    ),
    CashFlow(
        "Fun/Culture/Museums, galleries",
        8,
        14,
        0.4,
        ("museum",),
        ("Museum", "Gallery", "Aquarium"),
        ("entrance fee", "audio guide", "exhibition"),
    ),
    CashFlow(
        "Transport/Public",
        10,
        5,
        0.7,
        ("ticket machine",),
        ("Metro", "Airport Bus", "Ferry"),
        ("metro tickets", "airport transfer", "bus"),
    ),
    CashFlow(
        "Travel/Souvenirs",
        8,
        14,
        0.8,
        ("stand",),
        ("Souvenirs", "Ceramics", "Craft Market"),
        ("postcards", "fridge magnet", "souvenirs for family"),
    ),
)

INCOMES = (
    CashFlow(
        "Other income",
        5,
        30,
        0.9,
        ("Bazaar",),
        descriptions=("sold old phone", "sold books", "sold bike", "sold clothes"),
    ),
    CashFlow(
        "Reward",
        3,
        7,
        0.8,
        ("Alpha Bank", "Buyzone", "Survey Panel"),
        descriptions=("cashback", "referral bonus", "loyalty reward"),
    ),
    CashFlow(
        "Gift/Money",
        2,
        60,
        0.6,
        ("Grandma", "Parents"),
        descriptions=("birthday money", "for good grades", "Christmas money"),
    ),
    CashFlow(
        "Employment/Bonus",
        1,
        250,
        0.8,
        ("Freelance Client", "Agency Nine"),
        descriptions=("weekend gig", "consulting", "website for a friend"),
    ),
    CashFlow(
        "Tax Return",
        0.4,
        180,
        0.6,
        ("Tax Office",),
        descriptions=("tax return",),
    ),
)

INGREDIENTS = (
    "pasta", "rice", "chicken", "beef mince", "salmon", "tofu", "lentils", "beans",
    "eggs", "milk", "butter", "cheese", "yoghurt", "bread", "rolls", "flour", "sugar",
    "apples", "bananas", "oranges", "berries", "grapes", "tomatoes", "potatoes",
    "onions", "peppers", "carrots", "spinach", "mushrooms", "salad", "coffee", "tea",
    "juice", "wine", "beer", "chocolate", "biscuits", "crisps", "nuts", "ice cream",
    "bbq stuff", "curry paste", "olive oil", "spices", "frozen pizza", "soup",
)  # fmt: skip

PEOPLE = ("Adam", "Eve", "Daniel", "Sophie", "Martin", "Clara", "Oliver", "Nina")

EMPLOYERS = (
    "Northwind Logistics", "Bluepeak Software", "City Hospital", "Hartmann Engineering",
    "Lumen Energy", "Riverside School", "Oakfield Insurance", "Studio Meridian",
    "Vector Robotics", "Harbour Hotels", "Granite Construction", "State University",
)  # fmt: skip

GENERAL_TAGS = (
    "Family", "with friends", "work expense", "impulse buy", "tax deductible",
    "second-hand", "kids", "emergency",
)  # fmt: skip

PROJECTS = (
    "kitchen renovation", "bathroom renovation", "moving house", "garden", "wedding",
    "new baby", "home office", "balcony", "bike rebuild", "cottage", "workshop",
    "living room",
)  # fmt: skip
PROJECT_CATEGORIES = frozenset(
    ("Housing/Maintenance", "Electronics", "Other expenses", "Services/Post")
)

SURNAMES = (
    "Novak", "Smith", "Dvorak", "Miller", "Rossi", "Weber", "Fischer", "Moreau",
    "Kowalski", "Horvat", "Jensen", "Larsen", "Silva", "Garcia", "Murphy", "Walsh",
    "Becker", "Svoboda", "Cerny", "Hughes", "Baker", "Carter", "Dubois", "Lindberg",
    "Nowak", "Petrov", "Marino", "Costa", "Keller", "Brandt", "Olsen", "Fuchs",
)  # fmt: skip
ADJECTIVES = (
    "Golden", "Old", "Little", "Blue", "Red", "Green", "Happy", "Royal", "Silver",
    "Lucky", "White", "Black", "Quiet", "Sunny", "Hidden", "Crooked",
)  # fmt: skip
NOUNS = (
    "Lion", "Bear", "Fox", "Oak", "Anchor", "Mill", "Crown", "Garden", "Bridge",
    "Swan", "Rose", "Barrel", "Owl", "Lantern", "Harbour", "Star", "Stag", "Olive",
)  # fmt: skip
TOWNS = (
    "Riverside", "Old Town", "Westfield", "Northgate", "Hillcrest", "Lakeside",
    "Station Square", "Market Street", "Castle Hill", "Mill Lane", "Southbank",
    "Elm Park", "Kingsway", "Greenwood", "Harbourside", "University Quarter",
)  # fmt: skip

DESTINATIONS = (
    ("Prague", "CZK"), ("Brno", "CZK"), ("Český Krumlov", "CZK"), ("London", "GBP"),
    ("Edinburgh", "GBP"), ("York", "GBP"), ("Zürich", "CHF"), ("Geneva", "CHF"),
    ("Kraków", "PLN"), ("Gdańsk", "PLN"), ("Wrocław", "PLN"), ("New York", "USD"),
    ("Boston", "USD"), ("San Francisco", "USD"), ("Vienna", "EUR"), ("Salzburg", "EUR"),
    ("Rome", "EUR"), ("Venice", "EUR"), ("Florence", "EUR"), ("Naples", "EUR"),
    ("Palermo", "EUR"), ("Paris", "EUR"), ("Lyon", "EUR"), ("Nice", "EUR"),
    ("Barcelona", "EUR"), ("Madrid", "EUR"), ("Seville", "EUR"), ("Valencia", "EUR"),
    ("Lisbon", "EUR"), ("Porto", "EUR"), ("Madeira", "EUR"), ("Athens", "EUR"),
    ("Crete", "EUR"), ("Santorini", "EUR"), ("Berlin", "EUR"), ("Munich", "EUR"),
    ("Hamburg", "EUR"), ("Amsterdam", "EUR"), ("Bruges", "EUR"), ("Dublin", "EUR"),
    ("Galway", "EUR"), ("Helsinki", "EUR"), ("Tallinn", "EUR"), ("Riga", "EUR"),
    ("Ljubljana", "EUR"), ("Split", "EUR"), ("Dubrovnik", "EUR"), ("Malta", "EUR"),
)  # fmt: skip


class SecurityInfo(NamedTuple):
    name: str
    symbol: str
    type_: str
    currency: str
    price: float  # latest
    yearly_growth: float


PENSION_FUND = "Pension Fund"

# All securities are fictional. Every group of four contains a pension fund
# and securities in both currencies.
SECURITIES = (
    SecurityInfo("ABC Dynamic Fund", "", PENSION_FUND, "EUR", 2.9, 0.05),
    SecurityInfo("Globex All-World", "GXAW", "ETF", "EUR", 128, 0.07),
    SecurityInfo("Fizzy Cola", "FIZZ", "Stock", "USD", 71, 0.06),
    SecurityInfo("Globex Euro Bonds", "GXEB", "ETF", "EUR", 48, 0.02),
    SecurityInfo("ABC Balanced Fund", "", PENSION_FUND, "EUR", 1.9, 0.03),
    SecurityInfo("Orchard Computers", "ORCH", "Stock", "USD", 240, 0.12),
    SecurityInfo("Globex Emerging Markets", "GXEM", "ETF", "EUR", 34, 0.04),
    SecurityInfo("Bavarian Motors", "BVM", "Stock", "EUR", 88, 0.03),
    SecurityInfo("ABC Conservative Fund", "", PENSION_FUND, "EUR", 1.4, 0.01),
    SecurityInfo("Globex US 500", "GXUS", "ETF", "USD", 590, 0.08),
    SecurityInfo("Alpine Chocolate", "ALPC", "Stock", "EUR", 97, 0.05),
    SecurityInfo("Rainforest Retail", "RAIN", "Stock", "USD", 215, 0.13),
    SecurityInfo("Future 2050 Fund", "", PENSION_FUND, "EUR", 3.4, 0.06),
    SecurityInfo("Globex Real Estate", "GXRE", "ETF", "EUR", 27, 0.02),
    SecurityInfo("Polar Shipping", "POLR", "Stock", "EUR", 156, 0.04),
    SecurityInfo("Summit Bank", "SMBK", "Stock", "USD", 64, 0.02),
    SecurityInfo("Future 2040 Fund", "", PENSION_FUND, "EUR", 2.6, 0.04),
    SecurityInfo("Globex Small Cap", "GXSC", "ETF", "EUR", 61, 0.07),
    SecurityInfo("Quantum Chips", "QCHP", "Stock", "USD", 175, 0.18),
    SecurityInfo("Danube Energy", "DNBE", "Stock", "EUR", 41, 0.03),
    SecurityInfo("Green Horizon Fund", "", PENSION_FUND, "EUR", 1.7, 0.03),
    SecurityInfo("Globex Technology", "GXTC", "ETF", "USD", 310, 0.11),
    SecurityInfo("Vineyard Holdings", "VINE", "Stock", "EUR", 19, 0.01),
    SecurityInfo("Atlas Pharma", "ATLP", "Stock", "USD", 112, 0.05),
    SecurityInfo("Stable Income Fund", "", PENSION_FUND, "EUR", 1.2, 0.01),
    SecurityInfo("Globex Gold", "GXAU", "ETC", "EUR", 72, 0.06),
    SecurityInfo("Nordic Timber", "NTMB", "Stock", "EUR", 33, 0.03),
    SecurityInfo("Prairie Foods", "PRFD", "Stock", "USD", 54, 0.04),
    SecurityInfo("World Equity Fund", "", PENSION_FUND, "EUR", 4.1, 0.07),
    SecurityInfo("Globex Dividend", "GXDV", "ETF", "EUR", 39, 0.04),
    SecurityInfo("Starlight Studios", "STAR", "Stock", "USD", 92, 0.02),
    SecurityInfo("Iberian Telecom", "IBTL", "Stock", "EUR", 8, 0.01),
)
