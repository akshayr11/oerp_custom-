import frappe
from frappe import _
from frappe.utils import flt

FIELD = "custom_quantity_restriction"
RESTRICTED = "Qty Restriction"
UNRESTRICTED = "No Qty Restriction"


def quantity_policy(doc):
	return doc.get(FIELD) or RESTRICTED


def is_unrestricted(doc):
	return quantity_policy(doc) == UNRESTRICTED


def contract_currency(doc):
	currencies = {row.get("currency") for row in doc.get("vendor_contract_items_table") or []}
	if len(currencies) != 1 or not next(iter(currencies)):
		frappe.throw(_("A No Qty Restriction Vendor Contract must use one currency."))
	return next(iter(currencies))


def validate_contract_policy(doc):
	policy = quantity_policy(doc)
	if policy not in (RESTRICTED, UNRESTRICTED):
		frappe.throw(_("Select a valid Quantity Restriction."))

	before = doc.get_doc_before_save()
	if before and before.docstatus == 1 and quantity_policy(before) != policy:
		frappe.throw(_("Quantity Restriction cannot be changed after submission."))
	if policy == UNRESTRICTED:
		contract_currency(doc)
	doc.set(FIELD, policy)


def copy_quantity_policy(source, target):
	if target.meta.has_field(FIELD):
		target.set(FIELD, quantity_policy(source))


def sync_blanket_order_policy(doc):
	contract = doc.get("custom_vendor_contract") or doc.get("vendor_contract")
	policy = RESTRICTED
	if contract and doc.blanket_order_type == "Purchasing":
		policy = frappe.db.get_value("Vendor Contract", contract, FIELD) or RESTRICTED
	if policy not in (RESTRICTED, UNRESTRICTED):
		frappe.throw(_("Invalid Vendor Contract Quantity Restriction."))
	if doc.meta.has_field(FIELD):
		doc.set(FIELD, policy)
	if policy == UNRESTRICTED:
		doc.set("custom_contract_currency", contract_currency(frappe.get_doc("Vendor Contract", contract)))


def remaining_qty(doc, qty, ordered_qty):
	"""None denotes an open quantity, not a zero remaining balance."""
	if is_unrestricted(doc):
		return None
	return max(flt(qty) - flt(ordered_qty), 0)


def variation_values(doc, qty, rate, ordered_qty, ordered_value):
	"""Return applicable outstanding quantity/value and revised contract estimate/value."""
	qty, rate = flt(qty), flt(rate)
	if is_unrestricted(doc):
		return 0.0, 0.0, qty * rate
	remaining = max(qty - flt(ordered_qty), 0)
	outstanding = remaining * rate
	return remaining, outstanding, flt(ordered_value) + outstanding


def clear_quantity_source_links(row):
	# MR/SQ native links are used for ordered quantity updates. Open contracts
	# must not consume the original request/quotation entitlement repeatedly.
	for fieldname in (
		"material_request", "material_request_item",
		"supplier_quotation", "supplier_quotation_item",
	):
		row.set(fieldname, None)


def prepare_unrestricted_po_rows(doc):
	"""Remove native quantity-entitlement links before ERPNext validates the PO."""
	policies = {}
	for row in doc.get("items") or []:
		name = row.get("blanket_order")
		if not name:
			continue
		if name not in policies:
			policies[name] = frappe.db.get_value("Blanket Order", name, FIELD)
		if policies[name] == UNRESTRICTED:
			clear_quantity_source_links(row)
