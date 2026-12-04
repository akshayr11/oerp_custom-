# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document
from frappe import _


class VendorContract(Document):
	pass




def get_data():
    return {
        "fieldname": "vendor_contract",
        "transactions": [
            {"label": _("Purchasing"), "items": ["Blanket Order"]},
        ],
    }