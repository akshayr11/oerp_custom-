# import frappe
# from frappe import _
# from frappe.utils import cint
#
#
# @frappe.whitelist()
# def get_company_vat_template(company):
#     if not company:
#         return None
#
#     tax_template = frappe.db.get_value(
#         "Item Tax Template",
#         {
#             "company": company,
#             "title": "VAT-IN",
#             "disabled": 0
#         },
#         "name"
#     )
#
#     if not tax_template:
#         frappe.throw(
#             _("No active VAT-IN Item Tax Template found for company {0}.").format(
#                 company
#             )
#         )
#
#     return tax_template
#
#
# def set_contract_items_vat(doc, method=None):
#     tax_template = None
#
#     if cint(doc.vat_applicable):
#         if not doc.company:
#             frappe.throw(_("Please select a Company."))
#
#         tax_template = get_company_vat_template(doc.company)
#
#     for row in doc.vendor_contract_items_table:
#         row.item_tax_template = tax_template

import frappe
from frappe import _
from frappe.utils import cint


@frappe.whitelist()
def get_company_vat_template(company):
    if not company:
        return None

    tax_template = frappe.db.get_value(
        "Item Tax Template",
        {
            "company": company,
            "title": "VAT-IN",
            "disabled": 0
        },
        "name"
    )

    if not tax_template:
        frappe.throw(
            _("No active VAT-IN Item Tax Template found for company {0}.").format(
                company
            )
        )

    return tax_template


def set_contract_items_vat(doc, method=None):
    if cint(doc.get("custom_is_variation_contract")) or doc.get("custom_supplier_quotation"):
        # The source document provides the approved item tax templates.
        return
    tax_template = None

    if cint(doc.vat_applicable):
        if not doc.company:
            frappe.throw(_("Please select a Company."))

        tax_template = get_company_vat_template(doc.company)

    for row in doc.vendor_contract_items_table:
        row.item_tax_template = tax_template