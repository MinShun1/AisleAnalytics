"""The departments: one entry per page.

Single source for the sidebar navigation, page headers and links between
pages. A department is a presentation name; ``subject`` says in plain words
what the page analyses and is always shown next to it.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Department:
    aisle: int
    name: str
    subject: str
    page: str       # file under app_pages/; the URL path derives from it
    zone: str       # key of ZONES

    @property
    def path(self) -> str:
        return f"app_pages/{self.page}"


# zone key -> (name on the signboard, what the zone covers)
ZONES = {
    "floor": ("Shop Floor", "Amazon.in channel"),
    "back": ("Back of Store", "Wholesale, finance, data"),
}

STORE_OPS = Department(1, "Store Operations", "Executive overview", "1_Executive_Overview.py", "floor")
SALES = Department(2, "Sales Floor", "Sales performance", "2_Sales_Performance.py", "floor")
PRODUCTS = Department(3, "Product Department", "Product intelligence", "3_Product_Intelligence.py", "floor")
SERVICE = Department(4, "Service Desk", "Orders & cancellations", "4_Orders_Cancellations.py", "floor")
CUSTOMERS = Department(5, "Customer Insights", "Wholesale customers", "5_International_Customers.py", "back")
BACK_OFFICE = Department(6, "Back Office", "Finance & operations", "6_Finance_Operations.py", "back")
QUALITY = Department(7, "Quality Control", "Data quality & methodology", "7_Data_Quality_Methodology.py", "back")

DEPARTMENTS = [STORE_OPS, SALES, PRODUCTS, SERVICE, CUSTOMERS, BACK_OFFICE, QUALITY]
