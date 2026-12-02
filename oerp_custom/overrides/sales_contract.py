# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Map an approved (submitted) Sales Contract onto a Sales Invoice.

One function serves two different client call sites, per frappe.model.mapper's
own conventions:

- Sales Contract's own "Create > Sales Invoice" button
  (frappe.model.open_mapped_doc) calls this with a single positional arg
  (source_name) -- target_doc stays None, and get_mapped_doc builds a
  brand-new, unsaved Sales Invoice.

- Sales Invoice's own "Get Items From > Sales Contract" button
  (erpnext.utils.map_current_doc) calls this with source_name AND
  target_doc, where target_doc is the already-open invoice's current
  (possibly dirty) form state -- get_mapped_doc merges the contract's item
  rows into that same document instead of creating a new one.

Either way nothing is inserted or submitted here: the caller always ends up
with an unsaved document to review (add taxes, adjust quantities, etc.)
before saving -- unlike the fully-automatic Hiring Contract -> Purchase
Order flow in oerp_custom.overrides.hiring_contract, which inserts and
submits.
"""

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc

CONTRACT_FIELD = "custom_sales_contract_number"


@frappe.whitelist()
def make_sales_invoice(source_name, target_doc=None):
	source = frappe.get_doc("Sales Contract", source_name)

	if source.docstatus != 1:
		frappe.throw(_("A Sales Invoice can only be created from a submitted (approved) Sales Contract."))

	def set_missing_values(source, target):
		if target.customer and target.customer != source.customer:
			frappe.throw(
				_("This Sales Invoice is for Customer {0}, which does not match Sales Contract {1}'s Customer {2}.").format(
					frappe.bold(target.customer), frappe.bold(source.name), frappe.bold(source.customer)
				)
			)

		target.run_method("set_missing_values")
		target.run_method("calculate_taxes_and_totals")

	return get_mapped_doc(
		"Sales Contract",
		source_name,
		{
			"Sales Contract": {
				"doctype": "Sales Invoice",
				# Real field-name collisions between the two doctypes - left
				# unmapped, these would silently overwrite the invoice's own
				# naming series, inject an amended_from value that may not
				# even be a valid Sales Invoice (Link validation failure on
				# save), and clobber the invoice's own Remarks.
				"field_no_map": ["naming_series", "amended_from", "remarks"],
				"validation": {"docstatus": ["=", 1]},
			},
			"Sales Contract Items Table": {
				"doctype": "Sales Invoice Item",
				"field_map": {
					"item": "item_code",
					"item_name": "item_name",
					"item_description": "description",
					"uom": "uom",
					"qty": "qty",
					"rate": "rate",
				},
			},
		},
		target_doc,
		set_missing_values,
	)
	# custom_sales_contract_number is deliberately not in field_map:
	# get_mapped_doc auto-fills any empty target Link field whose `options`
	# equals the source doctype name with source_doc.name, and leaves an
	# already-set value alone on the merge (Get Items From) path.


def validate_contract_customer_match(doc, method=None):
	"""Sales Invoice.validate: a named Sales Contract must belong to this
	invoice's own Customer.

	The client only filters the Sales Contract Number dropdown to make this
	pleasant (public/js/sales_invoice.js); this is what actually enforces
	it for API/import-created invoices -- same convention as
	oerp_custom.overrides.item.validate_item_category.
	"""
	if not doc.get(CONTRACT_FIELD):
		return

	contract_customer = frappe.db.get_value("Sales Contract", doc.get(CONTRACT_FIELD), "customer")
	if contract_customer and contract_customer != doc.customer:
		frappe.throw(
			_("Sales Contract {0} belongs to Customer {1}, not {2}.").format(
				frappe.bold(doc.get(CONTRACT_FIELD)), frappe.bold(contract_customer), frappe.bold(doc.customer)
			),
			title=_("Contract / Customer Mismatch"),
		)
