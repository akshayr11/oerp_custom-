# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Purchase Order Additional Details from the Vendor Contract.

The PO's contract is the Vendor Contract on its lines (custom_vendor_contract, set from the
Blanket Order), else the one on a line's Blanket Order. While the PO is a draft, every save copies
the contract's WHT, Training Levy, PBG / ABG, Volume Discount, LD, Payment Terms, Incoterm and
Delivery / Service Location onto it (read-only on the form: the contract is the source). A PO
without a contract keeps what was entered by hand.

PBG / ABG = Yes: the guarantee document and its confirmation come from the contract (Frappe then
attaches the file to the PO as well, so PO users can open it). Only for a contract without the
document does the PO creator attach it and tick the confirmation before the PO can be saved.

Incoterm is for Purchase orders only: cleared on a Service order (Purchase Type Service, or a
Service / Hiring contract).
"""

import frappe
from frappe import _
from frappe.utils import cint

# PO field -> Vendor Contract field
TERMS = {
	"custom_wht_applicable": "wht_applicable",
	"custom_wht_rate": "wht_rate",
	"custom_training_fund_levy": "training_levy_applicable",
	"custom_training_levy_rate": "training_levy_rate",
	"custom_pbg": "pbg_applicable",
	"custom_abg": "abg_applicable",
	"custom_volume_discount_applicable": "volume_discount_applicable",
	"custom_volume_discount_rate": "volume_discount_rate",
	"custom_ld": "ld_applicable",
	"custom_ld_terms": "ld_terms",
	"custom_payment_term": "payment_term",
	"custom_delivery_location": "delivery_location",
	"incoterm": "incoterm",
}
# PO field -> Vendor Contract field: the guarantee documents. Copied only when the contract has
# them (a contract from before PBG / ABG had to be attached there keeps the PO's own).
ATTACHMENTS = {
	"custom_pbg_attachment": "pbg_attachment",
	"custom_pbg_attached": "pbg_attached",
	"custom_abg_attachment": "abg_attachment",
	"custom_abg_attached": "abg_attached",
}
# Yes/No -> the PO fields that go with it
DEPENDENT = {
	"custom_wht_applicable": ("custom_wht_rate",),
	"custom_training_fund_levy": ("custom_training_levy_rate",),
	"custom_pbg": ("custom_pbg_attachment", "custom_pbg_attached"),
	"custom_abg": ("custom_abg_attachment", "custom_abg_attached"),
	"custom_volume_discount_applicable": ("custom_volume_discount_rate",),
	"custom_ld": ("custom_ld_terms",),
}
SERVICE_CONTRACT_TYPES = ("Service", "Hiring")


def has_terms_fields(meta):
	return meta.has_field("custom_contract_ref")


def get_po_contract(doc):
	for row in doc.get("items") or []:
		if row.get("custom_vendor_contract"):
			return row.custom_vendor_contract
	blanket_orders = list({row.blanket_order for row in doc.get("items") or [] if row.get("blanket_order")})
	if blanket_orders and frappe.get_meta("Blanket Order").has_field("custom_vendor_contract"):
		return frappe.db.get_value(
			"Blanket Order", {"name": ("in", blanket_orders), "custom_vendor_contract": ("is", "set")}, "custom_vendor_contract"
		)
	return None


@frappe.whitelist()
def get_contract_terms(vendor_contract):
	"""{PO field: value} of the contract's terms (fields the site's contract does not have are skipped)."""
	frappe.has_permission("Vendor Contract", "read", vendor_contract, throw=True)
	meta = frappe.get_meta("Vendor Contract")
	fields = [f for f in TERMS.values() if meta.has_field(f)]
	attachment_fields = [f for f in ATTACHMENTS.values() if meta.has_field(f)]
	values = (
		frappe.db.get_value(
			"Vendor Contract", vendor_contract, fields + attachment_fields + ["service_type"], as_dict=True
		)
		or {}
	)
	terms = {po_field: values.get(vc_field) for po_field, vc_field in TERMS.items() if vc_field in fields}
	# PBG / ABG document and its confirmation, when the contract has the document
	for prefix, vc_prefix in (("custom_pbg", "pbg"), ("custom_abg", "abg")):
		if values.get(f"{vc_prefix}_attachment"):
			terms[f"{prefix}_attachment"] = values[f"{vc_prefix}_attachment"]
			terms[f"{prefix}_attached"] = cint(values.get(f"{vc_prefix}_attached"))
	terms["custom_contract_ref"] = vendor_contract
	terms["service_type"] = values.get("service_type")
	return terms


def is_service_order(doc):
	if doc.get("purchase_type") == "Service":
		return True
	contract = doc.get("custom_contract_ref")
	return bool(contract) and frappe.db.get_value("Vendor Contract", contract, "service_type") in SERVICE_CONTRACT_TYPES


def apply_contract_terms(doc, method=None):
	"""PO validate: the contract's terms, PBG / ABG attached and confirmed, no Incoterm on services."""
	if not has_terms_fields(doc.meta):
		return
	if doc.docstatus == 0:
		contract = get_po_contract(doc)
		if contract:
			terms = get_contract_terms(contract)
			terms.pop("service_type", None)
			for fieldname, value in terms.items():
				if doc.meta.has_field(fieldname):
					doc.set(fieldname, value)
		elif doc.get("custom_contract_ref"):
			doc.custom_contract_ref = None  # the lines no longer come from that contract

	for option, fields in DEPENDENT.items():
		if doc.get(option) != "Yes":
			for fieldname in fields:
				doc.set(fieldname, 0 if doc.meta.get_field(fieldname).fieldtype in ("Check", "Percent") else None)

	if is_service_order(doc):
		doc.incoterm = None
		if doc.meta.has_field("named_place"):
			doc.named_place = None

	for prefix, label in (("custom_pbg", "PBG"), ("custom_abg", "ABG")):
		if doc.get(prefix) != "Yes":
			continue
		if not doc.get(f"{prefix}_attachment"):
			frappe.throw(
				_("{0} is applicable on this order: attach the {0} document in Additional Details.").format(label),
				title=_("{0} Required").format(label),
			)
		if not cint(doc.get(f"{prefix}_attached")):
			frappe.throw(
				_("Tick 'I confirm the {0} has been attached' in Additional Details.").format(label),
				title=_("{0} Required").format(label),
			)
