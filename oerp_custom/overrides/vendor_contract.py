# # Copyright (c) 2026, akshay and contributors
# # For license information, please see license.txt
#
# """Vendor Contract server logic.
#
# - make_blanket_order: Vendor Contract > Blanket Order mapping (submitted only).
# - create_blanket_order_on_submit: on_submit, creates and submits that Blanket
#   Order automatically (one per contract).
# - block_cancel_if_purchase_orders: before_cancel, refuses when any linked
#   Blanket Order has a draft or submitted Purchase Order.
# - cancel_linked_blanket_orders: on_cancel, cancels the linked Blanket Orders.
# - get_vendor_contract_details: what the Blanket Order form fetches when a
#   Vendor Contract is picked (supplier, dates, service type, terms, items with
#   Item Tax Template). Items that do not fit the Service Type are left out.
# - validate_blanket_order_link: Blanket Order validate; the linked contract
#   must be submitted, Purchasing type, same supplier, and have no other
#   active Blanket Order.
# - validate_items_for_service_type: Vendor Contract validate; items must fit
#   the Contract Type (same rule as the item dropdown in vendor_contract.js).
# - set_contract_value: Vendor Contract validate; contract_value = sum of
#   qty * rate over the item rows (read-only field, always recomputed).
# - validate_hiring_fields: Vendor Contract validate; a Hiring contract needs a
#   Reg No on every item row; for other types Cost Center and Total Operational
#   Hours (shown only for Hiring) are cleared.
#
# Vendor Contract fieldnames used: vendor, contract_start_date,
# contract_end_date, company, service_type (label "Contract Type"), cost_center,
# total_operational_hours, vendor_contract_items_table
# (child: item, qty, rate, item_tax_template, reg_no).
# """
#
# import frappe
# from frappe import _
# from frappe.model.mapper import get_mapped_doc
# from frappe.utils import flt, get_link_to_form
#
# # Custom Fields on Blanket Order (Customize Form).
# # Keep in sync with public/js/blanket_order.js
# BO_VENDOR_CONTRACT_FIELD = "custom_vendor_contract"
# BO_SERVICE_TYPE_FIELD = "custom_contract_service_type"  # not custom_service_type: collides with PO's own field of that name
# BO_HOURS_FIELD = "custom_total_operational_hours"
# # Custom Field on Blanket Order Item
# BO_ITEM_REG_NO_FIELD = "custom_reg_no"
#
# # Keep in sync with VC_HIRING_ITEM_GROUP in vendor_contract.js
# HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring"
#
# TEXT_FIELDTYPES = ("Text Editor", "Small Text", "Text", "Long Text")
#
#
# # ---------------------------------------------------------------------------
# # Vendor Contract -> Blanket Order
# # ---------------------------------------------------------------------------
#
#
# @frappe.whitelist()
# def make_blanket_order(source_name, target_doc=None):
# 	def set_missing_values(source, target):
# 		target.blanket_order_type = "Purchasing"
# 		target.set(BO_VENDOR_CONTRACT_FIELD, source.name)
#
# 		if target.meta.has_field("vendor_contract"):
# 			target.vendor_contract = source.name
#
# 		if target.meta.has_field("custom_service_type"):
# 			target.custom_service_type = (
# 				source.type_of_service
# 				if source.service_type == "Service"
# 				else None
# 			)
#
# 		for row in target.get("items") or []:
# 			row.custom_cost_center = source.cost_center
#
# 	return get_mapped_doc(
# 		"Vendor Contract",
# 		source_name,
# 		{
# 			"Vendor Contract": {
# 				"doctype": "Blanket Order",
# 				"validation": {"docstatus": ["=", 1]},  # submitted only
# 				# naming_series is set from service_type in before_insert
# 				"field_no_map": ["naming_series", "amended_from"],
# 				"field_map": {
# 					"vendor": "supplier",
# 					"contract_start_date": "from_date",
# 					"contract_end_date": "to_date",
# 					"service_type": BO_SERVICE_TYPE_FIELD,
# 					"total_operational_hours": BO_HOURS_FIELD,
# 				},
# 			},
# 			"Vendor Contract Items Table": {
# 				"doctype": "Blanket Order Item",
# 				"field_map": {
# 					"item": "item_code",
# 					"item_tax_template": "custom_item_tax_template",
# 					"reg_no": BO_ITEM_REG_NO_FIELD,
# 				},
# 				"condition": lambda row: bool(row.item),
# 			},
# 		},
# 		target_doc,
# 		set_missing_values,
# 	)
#
#
# @frappe.whitelist()
# def get_vendor_contract_details(vendor_contract):
# 	vc = frappe.get_doc("Vendor Contract", vendor_contract)
# 	vc.check_permission("read")
#
# 	if vc.docstatus != 1:
# 		frappe.throw(_("Vendor Contract {0} must be submitted.").format(vc.name))
#
# 	rows = []
# 	for row in vc.get("vendor_contract_items_table") or []:
# 		rows.append({
# 			"item_code": row.get("item_code") or row.get("item"),
# 			"qty": flt(row.get("qty") or row.get("quantity")),
# 			"rate": flt(row.get("rate")),
# 			"item_tax_template": row.get("item_tax_template"),
# 			"reg_no": row.get("reg_no"),
# 		})
#
# 	# Items that don't fit the Service Type are left out and reported.
# 	bad = items_not_allowed(vc.service_type, [r["item_code"] for r in rows])
# 	items = [r for r in rows if r["item_code"] not in bad]
# 	skipped = [f"{code}: {reason}" for code, reason in bad.items()]
#
# 	# Terms: found by field type, so the exact fieldnames on Vendor Contract don't matter.
# 	meta = frappe.get_meta("Vendor Contract")
# 	tc_field = next(
# 		(df.fieldname for df in meta.fields
# 		 if df.fieldtype == "Link" and df.options == "Terms and Conditions"),
# 		None,
# 	)
# 	terms_field = next(
# 		(df.fieldname for df in meta.fields
# 		 if df.fieldtype in TEXT_FIELDTYPES and "term" in df.fieldname),
# 		None,
# 	)
#
# 	return {
# 		"supplier": vc.vendor,
# 		"from_date": vc.contract_start_date,
# 		"to_date": vc.contract_end_date,
# 		"service_type": vc.service_type,
# 		"total_operational_hours": flt(vc.get("total_operational_hours")),
# 		"company": vc.get("company"),
# 		"tc_name": vc.get(tc_field) if tc_field else None,
# 		"terms": vc.get(terms_field) if terms_field else None,
# 		"items": items,
# 		"skipped": skipped,
# 	}
#
#
# def validate_blanket_order_link(doc, method=None):
# 	"""Blanket Order validate: blocks a draft/cancelled contract or a different supplier."""
# 	vendor_contract = doc.get(BO_VENDOR_CONTRACT_FIELD)
# 	if not vendor_contract:
# 		return
#
# 	vc = frappe.db.get_value(
# 		"Vendor Contract", vendor_contract, ["docstatus", "vendor"], as_dict=True
# 	)
# 	if not vc or vc.docstatus != 1:
# 		frappe.throw(_("Vendor Contract {0} must be submitted.").format(vendor_contract))
# 	if doc.blanket_order_type != "Purchasing":
# 		frappe.throw(_("Only Purchasing Blanket Orders can link to a Vendor Contract."))
# 	if vc.vendor and doc.supplier != vc.vendor:
# 		frappe.throw(_("Supplier must match Vendor Contract vendor {0}.").format(vc.vendor))
#
# 	other = frappe.db.get_value(
# 		"Blanket Order",
# 		{BO_VENDOR_CONTRACT_FIELD: vendor_contract, "docstatus": ["<", 2], "name": ["!=", doc.name]},
# 		"name",
# 	)
# 	if other:
# 		frappe.throw(
# 			_("Vendor Contract {0} already has Blanket Order {1}.").format(
# 				vendor_contract, get_link_to_form("Blanket Order", other)
# 			)
# 		)
#
#
# # ---------------------------------------------------------------------------
# # Item rule by Service Type
# # ---------------------------------------------------------------------------
#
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
# 		fields=["name", "is_stock_item", "is_fixed_asset", "item_group"],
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
# 		elif service_type == "Assets" and not item.is_fixed_asset:
# 			bad[item.name] = _("not a fixed asset item (Is Fixed Asset is off)")
# 	return bad
#
#
# def validate_items_for_service_type(doc, method=None):
# 	"""Vendor Contract validate: same rule as the item dropdown; covers API, import
# 	and a changed Service Type."""
# 	rows = doc.get("vendor_contract_items_table") or []
# 	bad = items_not_allowed(doc.get("service_type"), [r.item for r in rows])
# 	if not bad:
# 		return
#
# 	lines = [
# 		_("Row {0}: {1} - {2}").format(r.idx, r.item, bad[r.item])
# 		for r in rows
# 		if r.item in bad
# 	]
# 	frappe.throw(
# 		_("These items are not allowed for Service Type {0}:").format(frappe.bold(doc.service_type))
# 		+ "<br>" + "<br>".join(lines),
# 		title=_("Item Not Allowed"),
# 	)
#
#
# def validate_hiring_fields(doc, method=None):
# 	"""Hiring: Reg No mandatory on every item row.
# 	Other types: Cost Center and Total Operational Hours are hidden, so cleared."""
# 	if doc.get("service_type") != "Hiring":
# 		if doc.get("total_operational_hours"):
# 			doc.total_operational_hours = 0
# 		if doc.get("cost_center"):
# 			doc.cost_center = None
# 		return
#
# 	missing = [
# 		str(r.idx)
# 		for r in doc.get("vendor_contract_items_table") or []
# 		if r.get("item") and not (r.get("reg_no") or "").strip()
# 	]
# 	if missing:
# 		frappe.throw(
# 			_("Reg No is mandatory for a Hiring contract. Missing in row(s): {0}").format(
# 				", ".join(missing)
# 			),
# 			title=_("Reg No Required"),
# 		)
#
#
# # ---------------------------------------------------------------------------
# # Submit / cancel: the contract's Blanket Order follows the contract
# # ---------------------------------------------------------------------------
#
#
# def _default_company():
# 	return frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default(
# 		"company"
# 	)
#
#
# def create_blanket_order_on_submit(doc, method=None):
# 	"""on_submit: create and submit the contract's Blanket Order.
#
# 	Runs inside the contract's submit: if the Blanket Order fails (missing
# 	dates, bad item), the contract submit is rolled back with that error.
# 	"""
# 	existing = frappe.db.get_value(
# 		"Blanket Order", {BO_VENDOR_CONTRACT_FIELD: doc.name, "docstatus": ["<", 2]}, "name"
# 	)
# 	if existing:
# 		return
#
# 	bo = make_blanket_order(doc.name)  # company maps from the contract
# 	if not bo.get("company"):
# 		bo.company = _default_company()  # older contracts saved before Company existed
#
# 	# System action on the user's behalf: Blanket Order rights not required.
# 	bo.flags.ignore_permissions = True
# 	bo.insert()
# 	bo.submit()
#
# 	frappe.msgprint(
# 		_("Blanket Order {0} created and submitted.").format(
# 			get_link_to_form("Blanket Order", bo.name)
# 		),
# 		alert=True,
# 		indicator="green",
# 	)
#
#
# def _active_blanket_orders(vendor_contract):
# 	return frappe.get_all(
# 		"Blanket Order",
# 		filters={BO_VENDOR_CONTRACT_FIELD: vendor_contract, "docstatus": ["<", 2]},
# 		pluck="name",
# 	)
#
#
# def block_cancel_if_purchase_orders(doc, method=None):
# 	"""before_cancel: no cancel while any linked Blanket Order has a Purchase Order."""
# 	blanket_orders = _active_blanket_orders(doc.name)
# 	if not blanket_orders:
# 		return
#
# 	purchase_orders = frappe.db.sql(
# 		"""
# 		select distinct po.name, po.docstatus, poi.blanket_order
# 		from `tabPurchase Order Item` poi
# 		inner join `tabPurchase Order` po on po.name = poi.parent
# 		where poi.blanket_order in %(blanket_orders)s
# 			and po.docstatus < 2
# 		order by po.name
# 		""",
# 		{"blanket_orders": blanket_orders},
# 		as_dict=True,
# 	)
# 	if not purchase_orders:
# 		return
#
# 	lines = [
# 		_("{0} ({1}) against Blanket Order {2}").format(
# 			get_link_to_form("Purchase Order", p.name),
# 			_("Draft") if p.docstatus == 0 else _("Submitted"),
# 			p.blanket_order,
# 		)
# 		for p in purchase_orders
# 	]
# 	frappe.throw(
# 		_("Vendor Contract {0} cannot be cancelled. Cancel or delete these Purchase Orders first:").format(
# 			frappe.bold(doc.name)
# 		)
# 		+ "<br>" + "<br>".join(lines),
# 		title=_("Purchase Orders Exist"),
# 	)
#
#
# def cancel_linked_blanket_orders(doc, method=None):
# 	"""on_cancel: cancel the submitted Blanket Orders of this contract.
#
# 	Runs before Frappe's linked-document check, so the contract cancel then
# 	passes. Draft Blanket Orders are left as they are; they can no longer be
# 	submitted because validate_blanket_order_link needs a submitted contract.
# 	"""
# 	for name in frappe.get_all(
# 		"Blanket Order", filters={BO_VENDOR_CONTRACT_FIELD: doc.name, "docstatus": 1}, pluck="name"
# 	):
# 		bo = frappe.get_doc("Blanket Order", name)
# 		bo.flags.ignore_permissions = True
# 		bo.cancel()
#
#
# @frappe.whitelist()
# def make_reg_no_fields():
# 	"""bench execute oerp_custom.overrides.vendor_contract.make_reg_no_fields
#
# 	One-off: this whole Vendor Contract -> Blanket Order -> PO feature (merged in from
# 	the server's own WIP branch) references several custom fields on Blanket Order /
# 	Blanket Order Item / Purchase Order Item that were never actually created anywhere
# 	in code (only referenced from public/js/blanket_order.js, overrides/blanket_order.py,
# 	overrides/vendor_contract.py) -- every one of them was a no-op field assignment, and
# 	submitting a Vendor Contract (on_submit -> create_blanket_order_on_submit) crashed
# 	outright with "Unknown column" once Blanket Order already had rows to insert.
#
# 	Creates all of them in one pass:
# 	  - Blanket Order: custom_vendor_contract (Link), custom_contract_service_type
# 	    (Select, same options as Vendor Contract.service_type), custom_total_operational_hours
# 	    (Float) -- see overrides/blanket_order.py's own module docstring.
# 	  - Blanket Order Item: custom_reg_no (Data), custom_item_tax_template (Link),
# 	    custom_ordered_value (Currency) -- see overrides/purchase_order.py's module
# 	    docstring ("the value twin of ERPNext's ordered_qty").
# 	  - Purchase Order Item: custom_reg_no (Data) -- new, not part of the merged-in
# 	    WIP; added so core's Blanket Order -> PO mapper (same-fieldname copy, same
# 	    mechanism as custom_vendor_contract) carries the reg. no. through to the PO
# 	    row automatically. See oerp_custom.overrides.hiring_vehicle.get_po_contract_units.
#
# 	Also drops Blanket Order's stale "custom_service_type" field if present -- its
# 	first name, before the Purchase Order field-name collision below was found.
# 	"""
# 	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
#
# 	create_custom_fields(
# 		{
# 			"Blanket Order": [
# 				{
# 					"fieldname": BO_VENDOR_CONTRACT_FIELD,
# 					"fieldtype": "Link",
# 					"label": "Vendor Contract",
# 					"options": "Vendor Contract",
# 					"insert_after": "supplier",
# 				},
# 				{
# 					"fieldname": BO_SERVICE_TYPE_FIELD,
# 					"fieldtype": "Select",
# 					"label": "Service Type",
# 					"options": "\nMaterial\nService\nHiring\nAssets",
# 					"insert_after": BO_VENDOR_CONTRACT_FIELD,
# 				},
# 				{
# 					"fieldname": BO_HOURS_FIELD,
# 					"fieldtype": "Float",
# 					"label": "Total Operational Hours",
# 					"insert_after": BO_SERVICE_TYPE_FIELD,
# 				},
# 			],
# 			"Blanket Order Item": [
# 				{
# 					"fieldname": BO_ITEM_REG_NO_FIELD,
# 					"fieldtype": "Data",
# 					"label": "Vehicle Reg. No.",
# 					"insert_after": "item_code",
# 				},
# 				{
# 					"fieldname": "custom_item_tax_template",
# 					"fieldtype": "Link",
# 					"label": "Item Tax Template",
# 					"options": "Item Tax Template",
# 					"insert_after": BO_ITEM_REG_NO_FIELD,
# 				},
# 				{
# 					"fieldname": "custom_ordered_value",
# 					"fieldtype": "Currency",
# 					"label": "Ordered Value",
# 					"read_only": 1,
# 					"insert_after": "custom_item_tax_template",
# 				},
# 				{
# 					# the Vendor Contract's cost center; copied to the PO row
# 					# (purchase_order.apply_blanket_order_item_tax)
# 					"fieldname": "custom_cost_center",
# 					"fieldtype": "Link",
# 					"label": "Cost Center",
# 					"options": "Cost Center",
# 					"insert_after": "party_item_code",
# 					"in_list_view": 1,
# 				},
# 			],
# 			"Purchase Order Item": [
# 				{
# 					"fieldname": BO_ITEM_REG_NO_FIELD,
# 					"fieldtype": "Data",
# 					"label": "Vehicle Reg. No.",
# 					"insert_after": "item_code",
# 				}
# 			],
# 		},
# 		update=True,
# 	)
#
# 	# The stale custom_service_type: its values move to custom_contract_service_type first.
# 	if frappe.db.exists("Custom Field", "Blanket Order-custom_service_type"):
# 		if frappe.db.has_column("Blanket Order", "custom_service_type"):
# 			frappe.db.sql(
# 				f"""update `tabBlanket Order` set `{BO_SERVICE_TYPE_FIELD}` = custom_service_type
# 				where ifnull(`{BO_SERVICE_TYPE_FIELD}`, '') = '' and ifnull(custom_service_type, '') != ''"""
# 			)
# 		frappe.delete_doc("Custom Field", "Blanket Order-custom_service_type", ignore_permissions=True)
#
# 	# Blank Service Type on a Blanket Order linked to a Vendor Contract: the contract's own.
# 	frappe.db.sql(
# 		f"""update `tabBlanket Order` bo
# 		inner join `tabVendor Contract` vc on vc.name = bo.`{BO_VENDOR_CONTRACT_FIELD}`
# 		set bo.`{BO_SERVICE_TYPE_FIELD}` = vc.service_type
# 		where ifnull(bo.`{BO_SERVICE_TYPE_FIELD}`, '') = '' and ifnull(vc.service_type, '') != ''"""
# 	)
# 	print("Blanket Order / Blanket Order Item / Purchase Order Item custom fields: done")
#
#
# def ensure_blanket_order_fields():
# 	"""after_migrate: make_reg_no_fields was a one-off to run by hand, so a site that never ran it
# 	(e.g. the server) had no Blanket Order Vendor Contract / Service Type columns at all and the
# 	whole Vendor Contract -> Blanket Order -> PO -> Equipment Timesheet / Hiring Receipt flow
# 	silently didn't connect. Safe to run on every migrate (update=True, backfills only blanks)."""
# 	make_reg_no_fields()
#
#
# def set_contract_value(doc, method=None):
# 	"""Vendor Contract validate: Contract Value = sum(qty * rate) of the item rows."""
# 	total = sum(
# 		flt(row.get("qty")) * flt(row.get("rate"))
# 		for row in doc.get("vendor_contract_items_table") or []
# 	)
# 	doc.contract_value = flt(total, doc.precision("contract_value"))

# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Vendor Contract server logic.

- make_blanket_order: Vendor Contract > Blanket Order mapping (submitted only).
- create_blanket_order_on_submit: on_submit, creates and submits that Blanket
  Order automatically (one per contract).
- block_cancel_if_purchase_orders: before_cancel, refuses when any linked
  Blanket Order has a draft or submitted Purchase Order.
- cancel_linked_blanket_orders: on_cancel, cancels the linked Blanket Orders.
- get_vendor_contract_details: what the Blanket Order form fetches when a
  Vendor Contract is picked (supplier, dates, service type, terms, items with
  Item Tax Template). Items that do not fit the Service Type are left out.
- validate_blanket_order_link: Blanket Order validate; the linked contract
  must be submitted, Purchasing type, same supplier, and have no other
  active Blanket Order.
- validate_items_for_service_type: Vendor Contract validate; items must fit
  the Contract Type (same rule as the item dropdown in vendor_contract.js).
- set_contract_value: Vendor Contract validate; contract_value = sum of
  qty * rate over the item rows (read-only field, always recomputed).
- validate_hiring_fields: Vendor Contract validate; a Hiring contract needs a
  Reg No on every item row; for other types Cost Center and Total Operational
  Hours (shown only for Hiring) are cleared.

Vendor Contract fieldnames used: vendor, contract_start_date,
contract_end_date, company, service_type (label "Contract Type"), cost_center,
total_operational_hours, vendor_contract_items_table
(child: item, qty, rate, item_tax_template, reg_no).
"""

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt, get_link_to_form

# Custom Fields on Blanket Order (Customize Form).
# Keep in sync with public/js/blanket_order.js
BO_VENDOR_CONTRACT_FIELD = "custom_vendor_contract"
BO_SERVICE_TYPE_FIELD = "custom_contract_service_type"  # not custom_service_type: collides with PO's own field of that name
BO_HOURS_FIELD = "custom_total_operational_hours"
# Custom Field on Blanket Order Item
BO_ITEM_REG_NO_FIELD = "custom_reg_no"

# Keep in sync with VC_HIRING_ITEM_GROUP in vendor_contract.js
HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring"

TEXT_FIELDTYPES = ("Text Editor", "Small Text", "Text", "Long Text")


# ---------------------------------------------------------------------------
# Vendor Contract -> Blanket Order
# ---------------------------------------------------------------------------


@frappe.whitelist()
def make_blanket_order(source_name, target_doc=None):
	from oerp_custom.doctype_functions.vendor_sq_comparison import copy_header, copy_bo_row
	def set_missing_values(source, target):
		target.blanket_order_type = "Purchasing"
		target.set(BO_VENDOR_CONTRACT_FIELD, source.name)

		if target.meta.has_field("vendor_contract"):
			target.vendor_contract = source.name

		if target.meta.has_field("custom_service_type"):
			target.custom_service_type = (
				source.type_of_service
				if source.service_type == "Service"
				else None
			)

		copy_header(source, target)

	return get_mapped_doc(
		"Vendor Contract",
		source_name,
		{
			"Vendor Contract": {
				"doctype": "Blanket Order",
				"validation": {"docstatus": ["=", 1]},  # submitted only
				# naming_series is set from service_type in before_insert
				"field_no_map": ["naming_series", "amended_from"],
				"field_map": {
					"vendor": "supplier",
					"contract_start_date": "from_date",
					"contract_end_date": "to_date",
					"service_type": BO_SERVICE_TYPE_FIELD,
					"total_operational_hours": BO_HOURS_FIELD,
				},
			},
			"Vendor Contract Items Table": {
				"doctype": "Blanket Order Item",
				"field_map": {
					"item": "item_code",
					"item_tax_template": "custom_item_tax_template",
					"reg_no": BO_ITEM_REG_NO_FIELD,
				},
				"condition": lambda row: bool(row.item),
				"postprocess": copy_bo_row,
			},
		},
		target_doc,
		set_missing_values,
	)


@frappe.whitelist()
def get_vendor_contract_details(vendor_contract):
	vc = frappe.get_doc("Vendor Contract", vendor_contract)
	vc.check_permission("read")

	if vc.docstatus != 1:
		frappe.throw(_("Vendor Contract {0} must be submitted.").format(vc.name))

	rows = []
	for row in vc.get("vendor_contract_items_table") or []:
		rows.append({
			"item_code": row.get("item_code") or row.get("item"),
			"qty": flt(row.get("qty") or row.get("quantity")),
			"rate": flt(row.get("rate")),
			"item_tax_template": row.get("item_tax_template"),
			"reg_no": row.get("reg_no"),
			"custom_vendor_contract_item": row.name,
			"custom_supplier_quotation_item": row.get("custom_supplier_quotation_item"),
			"custom_material_request_item": row.get("custom_material_request_item"),
			"custom_cost_center": row.get("custom_cost_center") or vc.get("cost_center"),
		})

	# Items that don't fit the Service Type are left out and reported.
	bad = items_not_allowed(vc.service_type, [r["item_code"] for r in rows])
	items = [r for r in rows if r["item_code"] not in bad]
	skipped = [f"{code}: {reason}" for code, reason in bad.items()]

	# Terms: found by field type, so the exact fieldnames on Vendor Contract don't matter.
	meta = frappe.get_meta("Vendor Contract")
	tc_field = next(
		(df.fieldname for df in meta.fields
		 if df.fieldtype == "Link" and df.options == "Terms and Conditions"),
		None,
	)
	terms_field = next(
		(df.fieldname for df in meta.fields
		 if df.fieldtype in TEXT_FIELDTYPES and "term" in df.fieldname),
		None,
	)

	return {
		"supplier": vc.vendor,
		"from_date": vc.contract_start_date,
		"to_date": vc.contract_end_date,
		"service_type": vc.service_type,
		"total_operational_hours": flt(vc.get("total_operational_hours")),
		"company": vc.get("company"),
		"custom_supplier_quotation": vc.get("custom_supplier_quotation"),
		"custom_material_request": vc.get("material_request"),
		"custom_contract_currency": vc.get("custom_contract_currency"),
		"tc_name": vc.get(tc_field) if tc_field else None,
		"terms": vc.get(terms_field) if terms_field else None,
		"items": items,
		"skipped": skipped,
	}


def validate_blanket_order_link(doc, method=None):
	"""Blanket Order validate: blocks a draft/cancelled contract or a different supplier."""
	vendor_contract = doc.get(BO_VENDOR_CONTRACT_FIELD)
	if not vendor_contract:
		return

	vc = frappe.db.get_value(
		"Vendor Contract", vendor_contract, ["docstatus", "vendor"], as_dict=True
	)
	if not vc or vc.docstatus != 1:
		frappe.throw(_("Vendor Contract {0} must be submitted.").format(vendor_contract))
	if doc.blanket_order_type != "Purchasing":
		frappe.throw(_("Only Purchasing Blanket Orders can link to a Vendor Contract."))
	if vc.vendor and doc.supplier != vc.vendor:
		frappe.throw(_("Supplier must match Vendor Contract vendor {0}.").format(vc.vendor))

	other = frappe.db.get_value(
		"Blanket Order",
		{BO_VENDOR_CONTRACT_FIELD: vendor_contract, "docstatus": ["<", 2], "name": ["!=", doc.name]},
		"name",
	)
	if other:
		frappe.throw(
			_("Vendor Contract {0} already has Blanket Order {1}.").format(
				vendor_contract, get_link_to_form("Blanket Order", other)
			)
		)


# ---------------------------------------------------------------------------
# Item rule by Service Type
# ---------------------------------------------------------------------------


def items_not_allowed(service_type, item_codes):
	"""{item_code: reason} for items the Service Type rule rejects."""
	item_codes = list({i for i in item_codes if i})
	if not service_type or not item_codes:
		return {}

	items = frappe.get_all(
		"Item",
		filters={"name": ["in", item_codes]},
		fields=["name", "is_stock_item", "is_fixed_asset", "item_group"],
	)

	hiring_groups = set()
	if service_type == "Hiring":
		hiring_groups = set(frappe.db.get_descendants("Item Group", HIRING_ITEM_GROUP) or [])
		hiring_groups.add(HIRING_ITEM_GROUP)

	bad = {}
	for item in items:
		if service_type == "Material" and not item.is_stock_item:
			bad[item.name] = _("not a stock item (Maintain Stock is off)")
		elif service_type == "Service" and item.is_stock_item:
			bad[item.name] = _("is a stock item (Maintain Stock is on)")
		elif service_type == "Hiring" and item.item_group not in hiring_groups:
			bad[item.name] = _("not in item group {0}").format(HIRING_ITEM_GROUP)
		elif service_type == "Assets" and not item.is_fixed_asset:
			bad[item.name] = _("not a fixed asset item (Is Fixed Asset is off)")
	return bad


def validate_items_for_service_type(doc, method=None):
	"""Vendor Contract validate: same rule as the item dropdown; covers API, import
	and a changed Service Type."""
	rows = doc.get("vendor_contract_items_table") or []
	bad = items_not_allowed(doc.get("service_type"), [r.item for r in rows])
	if not bad:
		return

	lines = [
		_("Row {0}: {1} - {2}").format(r.idx, r.item, bad[r.item])
		for r in rows
		if r.item in bad
	]
	frappe.throw(
		_("These items are not allowed for Service Type {0}:").format(frappe.bold(doc.service_type))
		+ "<br>" + "<br>".join(lines),
		title=_("Item Not Allowed"),
	)


def validate_hiring_fields(doc, method=None):
	"""Hiring: Reg No is optional (entered in the Equipment Register later); a reminder if missing.
	Other types: Cost Center and Total Operational Hours are hidden, so cleared."""
	if doc.get("service_type") != "Hiring":
		if doc.get("total_operational_hours"):
			doc.total_operational_hours = 0
		return

	missing = [
		str(r.idx)
		for r in doc.get("vendor_contract_items_table") or []
		if r.get("item") and not (r.get("reg_no") or "").strip()
	]
	if missing:
		# not mandatory: the Reg No is entered later in the Equipment Register, before mobilization
		frappe.msgprint(
			_("Reg No not entered in row(s) {0}. Enter it in the Equipment Register before mobilizing the equipment.").format(
				", ".join(missing)
			),
			title=_("Reg No"),
			indicator="blue",
			alert=True,
		)


# ---------------------------------------------------------------------------
# Submit / cancel: the contract's Blanket Order follows the contract
# ---------------------------------------------------------------------------


def _default_company():
	return frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default(
		"company"
	)


def create_blanket_order_on_submit(doc, method=None):
	"""on_submit: create and submit the contract's Blanket Order.

	Runs inside the contract's submit: if the Blanket Order fails (missing
	dates, bad item), the contract submit is rolled back with that error.
	"""
	existing = frappe.db.get_value(
		"Blanket Order", {BO_VENDOR_CONTRACT_FIELD: doc.name, "docstatus": ["<", 2]}, "name"
	)
	if existing:
		return

	bo = make_blanket_order(doc.name)  # company maps from the contract
	if not bo.get("company"):
		bo.company = _default_company()  # older contracts saved before Company existed

	# System action on the user's behalf: Blanket Order rights not required.
	bo.flags.ignore_permissions = True
	bo.insert()
	bo.submit()

	frappe.msgprint(
		_("Blanket Order {0} created and submitted.").format(
			get_link_to_form("Blanket Order", bo.name)
		),
		alert=True,
		indicator="green",
	)


def _active_blanket_orders(vendor_contract):
	return frappe.get_all(
		"Blanket Order",
		filters={BO_VENDOR_CONTRACT_FIELD: vendor_contract, "docstatus": ["<", 2]},
		pluck="name",
	)


def block_cancel_if_purchase_orders(doc, method=None):
	"""before_cancel: no cancel while any linked Blanket Order has a Purchase Order."""
	blanket_orders = _active_blanket_orders(doc.name)
	if not blanket_orders:
		return

	purchase_orders = frappe.db.sql(
		"""
		select distinct po.name, po.docstatus, poi.blanket_order
		from `tabPurchase Order Item` poi
		inner join `tabPurchase Order` po on po.name = poi.parent
		where poi.blanket_order in %(blanket_orders)s
			and po.docstatus < 2
		order by po.name
		""",
		{"blanket_orders": blanket_orders},
		as_dict=True,
	)
	if not purchase_orders:
		return

	lines = [
		_("{0} ({1}) against Blanket Order {2}").format(
			get_link_to_form("Purchase Order", p.name),
			_("Draft") if p.docstatus == 0 else _("Submitted"),
			p.blanket_order,
		)
		for p in purchase_orders
	]
	frappe.throw(
		_("Vendor Contract {0} cannot be cancelled. Cancel or delete these Purchase Orders first:").format(
			frappe.bold(doc.name)
		)
		+ "<br>" + "<br>".join(lines),
		title=_("Purchase Orders Exist"),
	)


def cancel_linked_blanket_orders(doc, method=None):
	"""on_cancel: cancel the submitted Blanket Orders of this contract.

	Runs before Frappe's linked-document check, so the contract cancel then
	passes. Draft Blanket Orders are left as they are; they can no longer be
	submitted because validate_blanket_order_link needs a submitted contract.
	"""
	for name in frappe.get_all(
		"Blanket Order", filters={BO_VENDOR_CONTRACT_FIELD: doc.name, "docstatus": 1}, pluck="name"
	):
		bo = frappe.get_doc("Blanket Order", name)
		bo.flags.ignore_permissions = True
		bo.cancel()


@frappe.whitelist()
def make_reg_no_fields():
	"""bench execute oerp_custom.overrides.vendor_contract.make_reg_no_fields

	One-off: this whole Vendor Contract -> Blanket Order -> PO feature (merged in from
	the server's own WIP branch) references several custom fields on Blanket Order /
	Blanket Order Item / Purchase Order Item that were never actually created anywhere
	in code (only referenced from public/js/blanket_order.js, overrides/blanket_order.py,
	overrides/vendor_contract.py) -- every one of them was a no-op field assignment, and
	submitting a Vendor Contract (on_submit -> create_blanket_order_on_submit) crashed
	outright with "Unknown column" once Blanket Order already had rows to insert.

	Creates all of them in one pass:
	  - Blanket Order: custom_vendor_contract (Link), custom_contract_service_type
	    (Select, same options as Vendor Contract.service_type), custom_total_operational_hours
	    (Float) -- see overrides/blanket_order.py's own module docstring.
	  - Blanket Order Item: custom_reg_no (Data), custom_item_tax_template (Link),
	    custom_ordered_value (Currency) -- see overrides/purchase_order.py's module
	    docstring ("the value twin of ERPNext's ordered_qty").
	  - Purchase Order Item: custom_reg_no (Data) -- new, not part of the merged-in
	    WIP; added so core's Blanket Order -> PO mapper (same-fieldname copy, same
	    mechanism as custom_vendor_contract) carries the reg. no. through to the PO
	    row automatically. See oerp_custom.overrides.hiring_vehicle.get_po_contract_units.

	Also drops Blanket Order's stale "custom_service_type" field if present -- its
	first name, before the Purchase Order field-name collision below was found.
	"""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(
		{
			"Blanket Order": [
				{
					"fieldname": BO_VENDOR_CONTRACT_FIELD,
					"fieldtype": "Link",
					"label": "Vendor Contract",
					"options": "Vendor Contract",
					"insert_after": "supplier",
				},
				{
					"fieldname": BO_SERVICE_TYPE_FIELD,
					"fieldtype": "Select",
					"label": "Service Type",
					"options": "\nMaterial\nService\nHiring\nAssets",
					"insert_after": BO_VENDOR_CONTRACT_FIELD,
				},
				{
					"fieldname": BO_HOURS_FIELD,
					"fieldtype": "Float",
					"label": "Total Operational Hours",
					"insert_after": BO_SERVICE_TYPE_FIELD,
				},
			],
			"Blanket Order Item": [
				{
					"fieldname": BO_ITEM_REG_NO_FIELD,
					"fieldtype": "Data",
					"label": "Vehicle Reg. No.",
					"insert_after": "item_code",
				},
				{
					"fieldname": "custom_item_tax_template",
					"fieldtype": "Link",
					"label": "Item Tax Template",
					"options": "Item Tax Template",
					"insert_after": BO_ITEM_REG_NO_FIELD,
				},
				{
					"fieldname": "custom_ordered_value",
					"fieldtype": "Currency",
					"label": "Ordered Value",
					"read_only": 1,
					"insert_after": "custom_item_tax_template",
				},
				{
					# the Vendor Contract's cost center; copied to the PO row
					# (purchase_order.apply_blanket_order_item_tax)
					"fieldname": "custom_cost_center",
					"fieldtype": "Link",
					"label": "Cost Center",
					"options": "Cost Center",
					"insert_after": "party_item_code",
					"in_list_view": 1,
				},
			],
			"Purchase Order Item": [
				{
					"fieldname": BO_ITEM_REG_NO_FIELD,
					"fieldtype": "Data",
					"label": "Vehicle Reg. No.",
					"insert_after": "item_code",
				}
			],
		},
		update=True,
	)

	# The stale custom_service_type: its values move to custom_contract_service_type first.
	if frappe.db.exists("Custom Field", "Blanket Order-custom_service_type"):
		if frappe.db.has_column("Blanket Order", "custom_service_type"):
			frappe.db.sql(
				f"""update `tabBlanket Order` set `{BO_SERVICE_TYPE_FIELD}` = custom_service_type
				where ifnull(`{BO_SERVICE_TYPE_FIELD}`, '') = '' and ifnull(custom_service_type, '') != ''"""
			)
		frappe.delete_doc("Custom Field", "Blanket Order-custom_service_type", ignore_permissions=True)

	# Blank Service Type on a Blanket Order linked to a Vendor Contract: the contract's own.
	frappe.db.sql(
		f"""update `tabBlanket Order` bo
		inner join `tabVendor Contract` vc on vc.name = bo.`{BO_VENDOR_CONTRACT_FIELD}`
		set bo.`{BO_SERVICE_TYPE_FIELD}` = vc.service_type
		where ifnull(bo.`{BO_SERVICE_TYPE_FIELD}`, '') = '' and ifnull(vc.service_type, '') != ''"""
	)
	print("Blanket Order / Blanket Order Item / Purchase Order Item custom fields: done")


def ensure_blanket_order_fields():
	"""after_migrate: make_reg_no_fields was a one-off to run by hand, so a site that never ran it
	(e.g. the server) had no Blanket Order Vendor Contract / Service Type columns at all and the
	whole Vendor Contract -> Blanket Order -> PO -> Equipment Timesheet / Hiring Receipt flow
	silently didn't connect. Safe to run on every migrate (update=True, backfills only blanks)."""
	make_reg_no_fields()


def set_contract_value(doc, method=None):
	"""Vendor Contract validate: Contract Value = sum(qty * rate) of the item rows."""
	total = sum(
		flt(row.get("qty")) * flt(row.get("rate"))
		for row in doc.get("vendor_contract_items_table") or []
	)
	doc.contract_value = flt(total, doc.precision("contract_value"))