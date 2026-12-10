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

from oerp_custom.overrides.hiring_receipt import get_row_details
from oerp_custom.overrides.hiring_vehicle import get_po_units_with_thresholds


@frappe.whitelist()
def create_hiring_receipt(source_name):
	source = frappe.get_doc("Equipment Timesheet", source_name)

	if source.docstatus != 1 or source.workflow_state != "Approved":
		frappe.throw(_("A Hiring Receipt can only be started from an Approved Equipment Timesheet."))

	hr = frappe.new_doc("Hiring Receipt")
	hr.hiring_contract = source.hiring_contract
	hr.purchase_order = source.purchase_order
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
		)
		hr.append("timesheets", {"timesheet": source_name, "equipment": row.equipment, **details})

	return hr


@frappe.whitelist()
def get_po_units(purchase_order):
	"""Backs the "Get -> Equipment from Purchase Order" button, mirroring
	get_equipment_from_contract's own frappe.client.get call for the Hiring Contract path.
	"""
	return get_po_units_with_thresholds(purchase_order)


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
		inner join `tabVendor Contract` vc on vc.name = poi.custom_vendor_contract
		where po.docstatus = 1
			and vc.service_type = 'Hiring'
			and po.name like %(txt)s
		order by po.name
		limit %(page_len)s offset %(start)s
		""",
		{"txt": f"%{txt}%", "start": start, "page_len": page_len},
	)
