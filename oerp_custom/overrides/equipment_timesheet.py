# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Start a Hiring Receipt from an approved Equipment Timesheet.

A voucher can span several timesheets (oerp_custom.overrides.hiring_receipt),
so this doesn't map the timesheet directly onto the voucher the way the
Hiring Contract -> Purchase Order step maps a contract onto a PO. It just
opens a new, unsaved voucher with Contract and Service Month/Year pre-filled
from this timesheet, and this timesheet's own equipment rows added as a
starting point — the user can add more timesheets for the same
contract/month from there, or remove rows, before submitting.
"""

import frappe
from frappe import _
from frappe.utils import getdate

from oerp_custom.overrides.hiring_receipt import get_company, get_row_details
from oerp_custom.overrides.hiring_vehicle import get_po_units_with_thresholds


@frappe.whitelist()
def create_hiring_receipt(source_name):
	source = frappe.get_doc("Equipment Timesheet", source_name)

	if source.docstatus != 1 or source.workflow_state != "Approved":
		frappe.throw(_("A Hiring Receipt can only be started from an Approved Equipment Timesheet."))

	hr = frappe.new_doc("Hiring Receipt")
	hr.hiring_contract = source.hiring_contract
	hr.purchase_order = source.purchase_order
	hr.company = get_company(hiring_contract=source.hiring_contract, purchase_order=source.purchase_order)
	date = getdate(source.service_from_date)
	hr.service_month = date.strftime("%B")
	hr.service_year = date.year

	for row in source.details:
		details = get_row_details(
			hiring_contract=source.hiring_contract,
			purchase_order=source.purchase_order,
			timesheet=source_name,
			equipment=row.equipment,
			vehicle_number=row.vehicle_number,
			timesheet_detail=row.name,
		)
		hr.append("timesheets", {"timesheet": source_name, "equipment": row.equipment, **details})

	return hr


def _hiring_po(purchase_order):
	po = frappe.get_doc("Purchase Order", purchase_order)
	po.check_permission("read")
	if po.docstatus != 1:
		frappe.throw(_("Purchase Order {0} must be submitted first.").format(frappe.bold(po.name)))
	units = get_po_units_with_thresholds(po.name)
	if not units:
		frappe.throw(
			_("Purchase Order {0} has no equipment rows linked to a Hiring Vendor Contract.").format(
				frappe.bold(po.name)
			)
		)
	return po, units


@frappe.whitelist()
def make_equipment_timesheet_from_po(source_name):
	"""Purchase Order > Create > Equipment Timesheet: a new, unsaved timesheet against this PO
	with its equipment rows already added -- same rows "Get > Equipment from Purchase Order"
	fills in. Vendor Contract / Blanket Order are set again on save (set_traceability)."""
	po, units = _hiring_po(source_name)

	ts = frappe.new_doc("Equipment Timesheet")
	ts.purchase_order = po.name
	ts.company = po.company
	ts.vendor_contract = units[0]["vendor_contract"]
	ts.blanket_order = next((r.blanket_order for r in po.items if r.get("blanket_order")), None)
	for unit in units:
		ts.append(
			"details",
			{
				"equipment": unit["equipment"],
				"equipment_name": unit.get("equipment_name"),
				"vehicle_number": unit.get("vehicle_number"),
				"rate": unit.get("rate"),
			},
		)
	return ts


@frappe.whitelist()
def make_hiring_receipt_from_po(source_name):
	"""Purchase Order > Create > Hiring Receipt: a new, unsaved receipt against this PO. Pick
	the Service Month/Year, then Get Items From > Timesheets pulls in the Approved timesheets."""
	po, _units = _hiring_po(source_name)

	hr = frappe.new_doc("Hiring Receipt")
	hr.purchase_order = po.name
	hr.company = po.company
	return hr


@frappe.whitelist()
def get_po_units(purchase_order):
	"""Backs the "Get -> Equipment from Purchase Order" button, mirroring
	get_equipment_from_contract's own frappe.client.get call for the Hiring Contract path.
	"""
	units = get_po_units_with_thresholds(purchase_order)
	# only Mobilized equipment with a Reg No goes on a timesheet
	skipped = [u.not_mobilized_reason for u in units if u.get("mobilized") is False]
	if skipped:
		frappe.msgprint(
			"<br>".join(skipped),
			title=_("Left out: not mobilized in the Equipment Register"),
			indicator="orange",
		)
	return [u for u in units if u.get("mobilized") is not False]


@frappe.whitelist()
def is_hiring_po(purchase_order):
	"""Purchase Order form: show Create > Equipment Timesheet / Hiring Receipt only when a row
	traces back (directly, or through its Blanket Order) to a Hiring-type Vendor Contract."""
	return bool(
		frappe.db.sql(
			"""
			select 1
			from `tabPurchase Order Item` poi
			left join `tabBlanket Order` bo on bo.name = poi.blanket_order
			inner join `tabVendor Contract` vc
				on vc.name = coalesce(nullif(poi.custom_vendor_contract, ''), bo.custom_vendor_contract)
			where poi.parent = %(po)s and vc.service_type = 'Hiring'
			limit 1
			""",
			{"po": purchase_order},
		)
	)


@frappe.whitelist()
def hiring_purchase_order_query(doctype, txt, searchfield, start, page_len, filters):
	"""Restricts Equipment Timesheet's Purchase Order field to POs that actually trace back
	to a Hiring-type Vendor Contract -- a Material/Service/Assets PO has no equipment rows to
	build a timesheet from in the first place.
	"""
	return frappe.db.sql(
		"""
		select distinct po.name
		from `tabPurchase Order` po
		inner join `tabPurchase Order Item` poi on poi.parent = po.name
		left join `tabBlanket Order` bo on bo.name = poi.blanket_order
		inner join `tabVendor Contract` vc
			on vc.name = coalesce(nullif(poi.custom_vendor_contract, ''), bo.custom_vendor_contract)
		where po.docstatus = 1
			and vc.service_type = 'Hiring'
			and po.name like %(txt)s
		order by po.name
		limit %(page_len)s offset %(start)s
		""",
		{"txt": f"%{txt}%", "start": start, "page_len": page_len},
	)
