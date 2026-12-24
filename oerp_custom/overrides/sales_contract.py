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
from frappe.utils import flt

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

		if source.get("company"):
			if target.company and target.company != source.company and target.get("items"):
				frappe.throw(
					_("This Sales Invoice is for Company {0}, but Sales Contract {1} is for {2}.").format(
						frappe.bold(target.company), frappe.bold(source.name), frappe.bold(source.company)
					)
				)
			target.company = source.company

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


def validate_invoice_against_contract(doc, method=None):
	"""Sales Invoice.validate: when invoiced against a Sales Contract
	(custom_sales_contract_number set):

	- Rate is self-healed back to the contract's own rate for that item --
	  the UI already makes Rate read-only in this case (via a property
	  setter, see make_fields below), this is the same server-side
	  self-heal convention as public/js/material_request.js's Last
	  Purchase UOM / fetch_from fields elsewhere in this app.
	- The cumulative Qty invoiced across every *other* submitted invoice
	  against this contract, plus this invoice's own rows, must not exceed
	  the contract's own Qty for that item.
	- The cumulative invoiced value (Net Total) across every other
	  submitted invoice against this contract, plus this invoice's own Net
	  Total, must not exceed the contract's own Contract Value.
	"""
	contract_name = doc.get(CONTRACT_FIELD)
	if not contract_name:
		return

	contract = frappe.get_doc("Sales Contract", contract_name)
	contract_rows = {}
	for row in contract.sales_contract_items_table:
		entry = contract_rows.setdefault(row.item, {"qty": 0.0, "rate": row.rate})
		entry["qty"] += flt(row.qty)

	invoiced_qty_by_item = {
		r.item_code: flt(r.qty)
		for r in frappe.db.sql(
			f"""
			select sii.item_code, sum(sii.qty) as qty
			from `tabSales Invoice Item` sii
			inner join `tabSales Invoice` si on si.name = sii.parent
			where si.docstatus = 1 and si.{CONTRACT_FIELD} = %(contract)s and si.name != %(name)s
			group by sii.item_code
			""",
			{"contract": contract_name, "name": doc.name or ""},
			as_dict=True,
		)
	}

	this_invoice_qty_by_item = {}
	rate_changed = False
	for row in doc.items:
		if not row.item_code:
			continue
		contract_row = contract_rows.get(row.item_code)
		if not contract_row:
			frappe.throw(
				_("Row {0}: Item {1} is not on Sales Contract {2}.").format(
					row.idx, frappe.bold(row.item_code), frappe.bold(contract_name)
				)
			)
		# only the qty can change: rate, discount and margin stay the contract's
		if flt(row.rate) != flt(contract_row["rate"]) or flt(row.get("discount_percentage")) or flt(row.get("discount_amount")) or flt(row.get("margin_rate_or_amount")):
			row.rate = contract_row["rate"]
			row.discount_percentage = 0
			row.discount_amount = 0
			row.margin_rate_or_amount = 0
			rate_changed = True
		this_invoice_qty_by_item[row.item_code] = this_invoice_qty_by_item.get(row.item_code, 0.0) + flt(row.qty)

	if rate_changed:
		# Net Total was already computed (by core's own validate, which runs before this hook)
		# off the un-healed rates -- recompute before checking the value cap below.
		doc.run_method("calculate_taxes_and_totals")

	for item_code, qty in this_invoice_qty_by_item.items():
		total_qty = invoiced_qty_by_item.get(item_code, 0.0) + qty
		contract_qty = contract_rows[item_code]["qty"]
		if total_qty > contract_qty:
			frappe.throw(
				_("Item {0}: total invoiced Qty ({1}) against Sales Contract {2} would exceed the contract's own Qty ({3}).").format(
					frappe.bold(item_code), total_qty, frappe.bold(contract_name), contract_qty
				),
				title=_("Exceeds Contract Quantity"),
			)

	invoiced_value = flt(
		frappe.db.sql(
			f"""
			select sum(net_total) from `tabSales Invoice`
			where docstatus = 1 and {CONTRACT_FIELD} = %(contract)s and name != %(name)s
			""",
			{"contract": contract_name, "name": doc.name or ""},
		)[0][0]
	)
	total_value = invoiced_value + flt(doc.net_total)
	if total_value > flt(contract.contract_value):
		frappe.throw(
			_("Total invoiced value ({0}) against Sales Contract {1} would exceed the contract's own Contract Value ({2}).").format(
				frappe.format_value(total_value, {"fieldtype": "Currency"}),
				frappe.bold(contract_name),
				frappe.format_value(contract.contract_value, {"fieldtype": "Currency"}),
			),
			title=_("Exceeds Contract Value"),
		)


@frappe.whitelist()
def make_rate_readonly():
	"""bench execute oerp_custom.overrides.sales_contract.make_rate_readonly

	One-off: Sales Invoice Item's Rate is read-only whenever its own invoice
	is against a Sales Contract -- same convention as
	oerp_custom.overrides.month_closing.make_fields.
	"""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(
		"Sales Invoice Item",
		"rate",
		"read_only_depends_on",
		f"eval:parent.{CONTRACT_FIELD}",
		"Data",
		validate_fields_for_doctype=False,
	)
	print("Sales Invoice Item.rate read-only when its invoice has a Sales Contract: done")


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

	contract_customer, contract_company = frappe.db.get_value(
		"Sales Contract", doc.get(CONTRACT_FIELD), ["customer", "company"]
	) or (None, None)
	if contract_company and contract_company != doc.company:
		frappe.throw(
			_("Sales Contract {0} belongs to Company {1}, not {2}.").format(
				frappe.bold(doc.get(CONTRACT_FIELD)), frappe.bold(contract_company), frappe.bold(doc.company)
			),
			title=_("Contract / Company Mismatch"),
		)
	if contract_customer and contract_customer != doc.customer:
		frappe.throw(
			_("Sales Contract {0} belongs to Customer {1}, not {2}.").format(
				frappe.bold(doc.get(CONTRACT_FIELD)), frappe.bold(contract_customer), frappe.bold(doc.customer)
			),
			title=_("Contract / Customer Mismatch"),
		)
