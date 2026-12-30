# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Material Request: contract type checkboxes, item rule, and Create > Vendor Contract.

The four checkboxes custom_by_material_, custom_by_service_, custom_by_hiring_
and custom_by_assets_ act as one choice (the form toggles them; validate_mr_contract_type rejects
more than one from the API or Data Import).

Item rule (same as Vendor Contract):
    By Material -> stock items only (Maintain Stock = 1)
    By Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
    By Assets   -> fixed asset items only (Is Fixed Asset = 1)
    By Service  -> left to the existing rule in overrides.service_naming

make_vendor_contract maps a submitted Material Request into a new Vendor
Contract: Contract Type from the checkbox, material_request link, items.
"""

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc

from oerp_custom.overrides.vendor_contract import items_not_allowed

# Checkbox fieldname -> Vendor Contract service_type ("Contract Type").
# Keep in sync with MR_TYPE_FIELDS in public/js/material_request_contract.js
MR_TYPE_FIELDS = {
    "custom_by_material_": "Material",
    "custom_by_service_": "Service",
    "custom_by_hiring_": "Hiring",
    "custom_by_assets_": "Assets",
}

# Service has its own rule in service_naming.validate_material_request.
TYPES_CHECKED_HERE = ("Material", "Hiring", "Assets")


def mr_contract_type(doc):
    for fieldname, contract_type in MR_TYPE_FIELDS.items():
        if doc.get(fieldname):
            return contract_type
    return None


def validate_mr_contract_type(doc, method=None):
    """Only one of the checkboxes; items must fit Material / Hiring / Assets."""
    checked = [f for f in MR_TYPE_FIELDS if doc.get(f)]
    if len(checked) > 1:
        meta = frappe.get_meta("Material Request")
        frappe.throw(
            _("Select only one of: {0}").format(
                ", ".join(frappe.bold(meta.get_label(f)) for f in MR_TYPE_FIELDS)
            ),
            title=_("One Type Only"),
        )

    contract_type = mr_contract_type(doc)
    if contract_type not in TYPES_CHECKED_HERE:
        return

    rows = doc.get("items") or []
    bad = items_not_allowed(contract_type, [r.item_code for r in rows])
    if not bad:
        return

    lines = [
        _("Row {0}: {1} - {2}").format(r.idx, r.item_code, bad[r.item_code])
        for r in rows
        if r.item_code in bad
    ]
    frappe.throw(
        _("These items are not allowed for {0}:").format(frappe.bold(contract_type))
        + "<br>" + "<br>".join(lines),
        title=_("Item Not Allowed"),
    )


@frappe.whitelist()
def make_vendor_contract_old(source_name, target_doc=None):
    """Material Request > Create > Vendor Contract (submitted MR only)."""

    def set_missing_values(source, target):
        target.material_request = source.name
        target.service_type = mr_contract_type(source)
        if source.get("custom_service_type") and not target.get("type_of_service"):
            target.type_of_service = source.custom_service_type

    return get_mapped_doc(
        "Material Request",
        source_name,
        {
            "Material Request": {
                "doctype": "Vendor Contract",
                "validation": {"docstatus": ["=", 1]},
                "field_no_map": ["naming_series", "amended_from", "status"],
            },
            "Material Request Item": {
                "doctype": "Vendor Contract Items Table",
                # item_name, qty, uom, rate map by same name
                "field_map": {
                    "item_code": "item",
                    "description": "item_description",
                },
                "condition": lambda row: bool(row.item_code),
            },
        },
        target_doc,
        set_missing_values,
    )


@frappe.whitelist()
def make_vendor_contract(source_name, target_doc=None):
    """Material Request > Create > Vendor Contract (submitted MR only)."""

    def set_missing_values(source, target):
        target.material_request = source.name
        target.service_type = mr_contract_type(source)

        if source.get("custom_service_type") and not target.get("type_of_service"):
            target.type_of_service = source.custom_service_type

        target.custom_is_variation_contract = 0
        target.custom_original_vendor_contract = None
        target.custom_previous_vendor_contract = None
        target.custom_variation_material_request = None
        target.custom_variation_number = 0
        target.custom_contract_status = "Active"
        target.custom_superseded_by = None
        target.custom_previously_ordered_value = 0
        target.custom_outstanding_contract_value = 0
        target.custom_net_variation_value = 0

    return get_mapped_doc(
        "Material Request",
        source_name,
        {
            "Material Request": {
                "doctype": "Vendor Contract",
                "validation": {
                    "docstatus": ["=", 1]
                },
                "field_no_map": [
                    "naming_series",
                    "amended_from",
                    "status",
                    "custom_is_contract_variation",
                    "custom_is_variation_contract",
                    "custom_original_vendor_contract",
                    "custom_previous_vendor_contract",
                    "custom_variation_material_request",
                    "custom_variation_number",
                    "custom_contract_status",
                    "custom_superseded_by",
                    "custom_contract_currency",
                    "custom_previously_ordered_value",
                    "custom_outstanding_contract_value",
                    "custom_net_variation_value",
                ],
            },
            "Material Request Item": {
                "doctype": "Vendor Contract Items Table",
                "field_map": {
                    "item_code": "item",
                    "description": "item_description",
                    "name": "custom_material_request_item",
                    "cost_center": "custom_cost_center",
                },
                "field_no_map": [
                    "custom_previously_ordered_qty",
                    "custom_previously_ordered_value",
                    "custom_outstanding_qty",
                    "custom_outstanding_value",
                    "custom_revised_total_value",
                ],
                "condition": lambda row: bool(row.item_code),
            },
        },
        target_doc,
        set_missing_values,
    )