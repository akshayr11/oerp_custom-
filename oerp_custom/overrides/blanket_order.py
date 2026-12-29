# # Copyright (c) 2026, akshay and contributors
# # For license information, please see license.txt
#
# """Blanket Order: naming series by Service Type.
#
# Custom Fields on Blanket Order (Customize Form):
#     custom_vendor_contract       Link -> Vendor Contract
#     custom_contract_service_type  Select: Material / Service / Hiring / Assets
#
# (Named custom_contract_service_type, not custom_service_type, because Purchase
# Order already has its own unrelated custom_service_type -- a Link to Item Group
# used by the Service-type Material Request flow. Same fieldname on both doctypes
# would make core's Blanket Order -> PO mapper's same-fieldname copy silently
# overwrite that field with this one's Select value, which isn't a valid Item
# Group -- this is exactly what happened before the rename, caught only once a
# Blanket Order -> PO was actually made through the real "Make" button rather
# than a hand-built test PO.)
#
# Series:
#     Material -> BLR-MAT-.YYYY.-.#####
#     Service  -> BLR-SER-.YYYY.-.#####
#     Hiring   -> BLR-HIR-.YYYY.-.#####
#     Assets   -> BLR-AST-.YYYY.-.#####
#     blank    -> BLR-OTH-.YYYY.-.#####
# """
#
# import frappe
# from frappe import _
#
# # Keep in sync with public/js/blanket_order.js
# # SERVICE_TYPE_FIELD = "custom_contract_service_type"
# SERVICE_TYPE_FIELD = "service_type"
#
# # Keep in sync with BO_SERIES in public/js/blanket_order.js
# BLANKET_ORDER_SERIES = {
# 	"Material": "BLR-MAT-.YYYY.-.#####",
# 	"Service": "BLR-SER-.YYYY.-.#####",
# 	"Hiring": "BLR-HIR-.YYYY.-.#####",
# 	"Assets": "BLR-AST-.YYYY.-.#####",
# }
# DEFAULT_SERIES = "BLR-OTH-.YYYY.-.#####"
#
# HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring"
#
#
# def before_insert_blanket_order(doc, method=None):
# 	# Frappe names the doc right after before_insert, so set the series here.
# 	doc.naming_series = BLANKET_ORDER_SERIES.get(doc.get(SERVICE_TYPE_FIELD), DEFAULT_SERIES)
#
#
# def validate_service_type_locked(doc, method=None):
# 	# The name is fixed at insert; changing Service Type later would mismatch it.
# 	if not doc.is_new() and doc.has_value_changed(SERVICE_TYPE_FIELD):
# 		frappe.throw(
# 			_("Service Type cannot be changed after saving. It decides the series ({0}).").format(
# 				doc.name
# 			)
# 		)
#
# def items_not_allowed(service_type, item_codes):
# 	"""{item_code: reason} for items the Service Type rule rejects."""
# 	item_codes = list({i for i in item_codes if i})
# 	if not service_type or not item_codes:
# 		return {}
#
# 	items = frappe.get_all(
# 		"Item",
# 		filters={"name": ["in", item_codes]},
# 		fields=["name", "is_stock_item", "item_group"],
# 	)
#
# 	hiring_groups = set()
# 	if service_type == "Hiring":
# 		hiring_groups = set(frappe.db.get_descendants("Item Group", HIRING_ITEM_GROUP) or [])
# 		hiring_groups.add(HIRING_ITEM_GROUP)
#
# 	bad = {}
# 	for item in items:
# 		if service_type == "Material" and not item.is_stock_item:
# 			bad[item.name] = _("not a stock item (Maintain Stock is off)")
# 		elif service_type == "Service" and item.is_stock_item:
# 			bad[item.name] = _("is a stock item (Maintain Stock is on)")
# 		elif service_type == "Hiring" and item.item_group not in hiring_groups:
# 			bad[item.name] = _("not in item group {0}").format(HIRING_ITEM_GROUP)
# 	return bad
#
#
# class BlanketOrderHiringMixin:
# 	"""Registered in hooks.py via extend_doctype_class for Blanket Order.
#
# 	Core's own validate_duplicate_items (erpnext.manufacturing.doctype.blanket_order
# 	.blanket_order.BlanketOrder) rejects any item code appearing on more than one
# 	row. Correct for Material/Service/Assets, but wrong for Hiring: the same
# 	equipment can be hired as several different vehicles (Reg. No.) on one
# 	contract, each its own row -- see oerp_custom.overrides.hiring_vehicle's own
# 	module docstring. Skipped only when Service Type is Hiring; every other
# 	service type keeps core's own duplicate-item check unchanged.
# 	"""
#
# 	def validate_duplicate_items(self):
# 		if self.get(SERVICE_TYPE_FIELD) == "Hiring":
# 			return
# 		super().validate_duplicate_items()
#
#
# def validate_items_for_service_type(doc, method=None):
# 	"""Same rule as the item dropdown; covers API, import and changed Service Type."""
# 	rows = doc.get("items") or []
# 	bad = items_not_allowed(doc.get("service_type"), [r.item_code for r in rows])
# 	if not bad:
# 		return
#
# 	lines = [
# 		_("Row {0}: {1} - {2}").format(r.idx, r.item_code, bad[r.item_code])
# 		for r in rows
# 		if r.item_code in bad
# 	]
# 	frappe.throw(
# 		_("These items are not allowed for Service Type {0}:").format(frappe.bold(doc.service_type))
# 		+ "<br>" + "<br>".join(lines),
# 		title=_("Item Not Allowed"),
# 	)


# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _


SERVICE_TYPE_FIELD = "service_type"

BLANKET_ORDER_SERIES = {
    "Material": "BLR-MAT-.YYYY.-.#####",
    "Service": "BLR-SER-.YYYY.-.#####",
    "Hiring": "BLR-HIR-.YYYY.-.#####",
    "Assets": "BLR-AST-.YYYY.-.#####",
    "Asset": "BLR-AST-.YYYY.-.#####",
}

DEFAULT_SERIES = "BLR-OTH-.YYYY.-.#####"

HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring"


def sync_contract_details_old(doc, method=None):
    vendor_contract = (
        doc.get("vendor_contract")
        or doc.get("custom_vendor_contract")
    )

    if not vendor_contract:
        return

    if (
        doc.get("vendor_contract")
        and doc.get("custom_vendor_contract")
        and doc.vendor_contract != doc.custom_vendor_contract
    ):
        frappe.throw(
            _("Blanket Order Vendor Contract references do not match.")
        )

    vc = frappe.db.get_value(
        "Vendor Contract",
        vendor_contract,
        [
            "service_type",
            "type_of_service",
            "company"
        ],
        as_dict=True
    )

    if not vc:
        frappe.throw(
            _("Vendor Contract {0} does not exist.").format(
                vendor_contract
            )
        )

    if doc.company and vc.company != doc.company:
        frappe.throw(
            _("Vendor Contract {0} belongs to a different company.").format(
                vendor_contract
            )
        )

    doc.vendor_contract = vendor_contract
    doc.custom_vendor_contract = vendor_contract
    doc.service_type = vc.service_type

    doc.custom_service_type = (
        vc.type_of_service
        if vc.service_type == "Service"
        else None
    )


def sync_contract_details(doc, method=None):
    vendor_contract = (
        doc.get("vendor_contract")
        or doc.get("custom_vendor_contract")
    )

    if not vendor_contract:
        return

    vc = frappe.db.get_value(
        "Vendor Contract",
        vendor_contract,
        [
            "service_type",
            "type_of_service",
            "company",
            "cost_center"
        ],
        as_dict=True
    )

    if not vc:
        frappe.throw(
            _("Vendor Contract {0} does not exist.").format(
                vendor_contract
            )
        )

    if vc.company != doc.company:
        frappe.throw(
            _("Vendor Contract belongs to a different company.")
        )

    doc.vendor_contract = vendor_contract
    doc.custom_vendor_contract = vendor_contract
    doc.service_type = vc.service_type

    if doc.meta.has_field("custom_contract_service_type"):
        doc.custom_contract_service_type = vc.service_type

    if doc.meta.has_field("custom_service_type"):
        doc.custom_service_type = (
            vc.type_of_service
            if vc.service_type == "Service"
            else None
        )

    for row in doc.get("items") or []:
        row.custom_cost_center = vc.cost_center
	    

def before_insert_blanket_order(doc, method=None):
    sync_contract_details(doc)

    doc.naming_series = BLANKET_ORDER_SERIES.get(
        doc.get(SERVICE_TYPE_FIELD),
        DEFAULT_SERIES
    )


def validate_service_type_locked(doc, method=None):
    if not doc.is_new() and doc.has_value_changed(
        SERVICE_TYPE_FIELD
    ):
        frappe.throw(
            _(
                "Contract Type cannot be changed after saving. "
                "It decides the series ({0})."
            ).format(doc.name)
        )


def items_not_allowed(service_type, item_codes):
    item_codes = list({
        i for i in item_codes if i
    })

    if not service_type or not item_codes:
        return {}

    items = frappe.get_all(
        "Item",
        filters={
            "name": ["in", item_codes]
        },
        fields=[
            "name",
            "is_stock_item",
            "item_group"
        ],
    )

    hiring_groups = set()

    if service_type == "Hiring":
        hiring_groups = set(
            frappe.db.get_descendants(
                "Item Group",
                HIRING_ITEM_GROUP
            ) or []
        )

        hiring_groups.add(HIRING_ITEM_GROUP)

    bad = {}

    for item in items:
        if service_type == "Material" and not item.is_stock_item:
            bad[item.name] = _(
                "not a stock item (Maintain Stock is off)"
            )

        elif service_type == "Service" and item.is_stock_item:
            bad[item.name] = _(
                "is a stock item (Maintain Stock is on)"
            )

        elif (
            service_type == "Hiring"
            and item.item_group not in hiring_groups
        ):
            bad[item.name] = _(
                "not in item group {0}"
            ).format(HIRING_ITEM_GROUP)

    return bad


# class BlanketOrderHiringMixin:
#
#     def validate_duplicate_items(self):
#         if self.get(SERVICE_TYPE_FIELD) == "Hiring":
#             return
#
#         super().validate_duplicate_items()

class BlanketOrderHiringMixin:

    def validate_duplicate_items(self):
        if self.blanket_order_type == "Purchasing":
            return

        if self.get(SERVICE_TYPE_FIELD) == "Hiring":
            return

        return super().validate_duplicate_items()

    def update_ordered_qty(self):
        if self.blanket_order_type != "Purchasing":
            return super().update_ordered_qty()

        from oerp_custom.overrides.blanket_order_rows import (
            sync_balances
        )

        sync_balances([self.name])


def validate_items_for_service_type(doc, method=None):
    rows = doc.get("items") or []

    contract_type = doc.get(SERVICE_TYPE_FIELD)

    bad = items_not_allowed(
        contract_type,
        [r.item_code for r in rows]
    )

    if not bad:
        return

    lines = [
        _("Row {0}: {1} - {2}").format(
            r.idx,
            r.item_code,
            bad[r.item_code]
        )
        for r in rows
        if r.item_code in bad
    ]

    frappe.throw(
        _("These items are not allowed for Contract Type {0}:").format(
            frappe.bold(contract_type)
        )
        + "<br>"
        + "<br>".join(lines),
        title=_("Item Not Allowed"),
    )