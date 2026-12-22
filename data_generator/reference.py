"""Fixed reference data for the fictional Global Retail Distribution Group.

Everything here is invented. FX rates are *synthetic constants* (USD per one unit of local
currency), not market data, so results are reproducible.
"""
from __future__ import annotations

from datetime import date

SEED = 20261130
START = date(2024, 12, 1)
END = date(2026, 11, 30)  # 24 full months

FX_USD = {"USD": 1.0, "GBP": 1.27, "EUR": 1.08, "INR": 0.012, "AED": 0.272, "AUD": 0.66, "BRL": 0.18}

# id, name, region, currency, demand share, annual growth, price index, distributors, accounts
MARKETS = [
    ("US", "United States", "North America", "USD", 0.27, 0.06, 1.00, 5, 46),
    ("GB", "United Kingdom", "Europe", "GBP", 0.16, 0.03, 1.05, 4, 30),
    ("DE", "Germany", "Europe", "EUR", 0.14, 0.05, 1.03, 3, 26),
    ("FR", "France", "Europe", "EUR", 0.11, 0.01, 1.04, 3, 22),
    ("IN", "India", "Asia Pacific", "INR", 0.12, 0.22, 0.62, 4, 28),
    ("AE", "United Arab Emirates", "Middle East", "AED", 0.06, 0.14, 1.08, 2, 14),
    ("AU", "Australia", "Asia Pacific", "AUD", 0.08, 0.04, 1.06, 2, 18),
    ("BR", "Brazil", "Latin America", "BRL", 0.06, -0.04, 0.78, 2, 16),
]

# category -> (sub-categories, median USD list price, cost ratio, demand share, seasonal peak month)
CATEGORIES = {
    "Beverages": (["Juices", "Sparkling Water", "Iced Tea", "Coffee"], 4.2, 0.58, 0.24, 7),
    "Snacks": (["Crisps", "Nuts", "Biscuits", "Cereal Bars"], 3.4, 0.55, 0.22, 12),
    "Personal Care": (["Shampoo", "Skin Care", "Oral Care", "Deodorant"], 7.8, 0.46, 0.17, 5),
    "Household": (["Laundry", "Dish Care", "Surface Care", "Paper Goods"], 8.6, 0.60, 0.16, 3),
    "Dairy & Chilled": (["Yoghurt", "Cheese", "Chilled Desserts"], 3.9, 0.66, 0.12, 6),
    "Health & Wellness": (["Vitamins", "Protein", "Herbal"], 14.5, 0.42, 0.09, 1),
}

# Fictional brands; any resemblance to a real brand is coincidental.
BRANDS = ["Brightwell", "Corvane", "Dunmere", "Elstra", "Farrowby", "Halden Fields", "Juniva", "Kestrow",
          "Lumora", "Marlowe & Pike", "Northlea", "Ostrava Springs"]

ACCOUNT_TYPES = [("Supermarket Chain", 0.34, 1.6), ("Convenience Group", 0.22, 0.7), ("Online Retailer", 0.14, 1.1),
                 ("Wholesaler", 0.18, 1.3), ("Pharmacy Group", 0.12, 0.6)]
NAME_A = ["Amber", "Beacon", "Cedar", "Delta", "Evergreen", "Falcon", "Granite", "Harbour", "Indigo", "Jade", "Keystone",
          "Lantern", "Meadow", "Nimbus", "Orchard", "Pioneer", "Quarry", "Riverside", "Summit", "Tidewater", "Union",
          "Vantage", "Willow", "Yarrow", "Zenith"]
NAME_B = {"Supermarket Chain": ["Markets", "Superstores", "Foods"], "Convenience Group": ["Corner", "Express", "Stop"],
          "Online Retailer": ["Direct", "Basket Online", "Cart"], "Wholesaler": ["Wholesale", "Cash & Carry", "Supply"],
          "Pharmacy Group": ["Pharmacy", "Health Stores", "Chemists"]}
DISTRIBUTOR_NAMES = ["Alder", "Birchline", "Coastway", "Dockside", "Eastgate", "Fairhaul", "Gridline", "Highroad", "Interlink",
                     "Junction", "Kingsway", "Longhaul", "Midland", "Northport", "Overland", "Palmera", "Quayside", "Redwood",
                     "Southgate", "Transvale", "Unity", "Valewood", "Westbridge", "Yellowline", "Zephyr"]

CATEGORY_VARIANTS = {
    "Beverages": ["beverages", "BEVERAGES ", "Bev."],
    "Snacks": ["snacks", "SNACK", "Snacks "],
    "Personal Care": ["personal care", "Personal-Care", "PersonalCare"],
    "Household": ["household", "House Hold", "HOUSEHOLD"],
    "Dairy & Chilled": ["Dairy and Chilled", "dairy & chilled", "Dairy/Chilled"],
    "Health & Wellness": ["Health and Wellness", "health & wellness", "Health&Wellness"],
}

# How many of each defect to inject. Tests assert the pipeline finds exactly these.
DEFECTS = {"MISSING_PRODUCT_ID": 300, "INVALID_CURRENCY": 200, "INVALID_NUMERIC": 250, "INVALID_DATE": 100,
           "UNKNOWN_PRODUCT": 100, "UNKNOWN_ACCOUNT": 100}
DUPLICATE_ROWS = 800
MISSING_ACCOUNT_NAMES = 5
