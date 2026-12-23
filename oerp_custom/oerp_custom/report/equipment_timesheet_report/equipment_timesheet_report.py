# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Equipment Timesheet Report ("TIME SHEET REPORT" on the printed header,
matching the legacy report). One row per equipment/vehicle line inside a
submitted Hiring Receipt's own Timesheets table -- that table (Hiring
Receipt Timesheet) already carries everything the legacy columns need
(Contract No via the parent's hiring_contract, Vendor Name, Description,
From/To, Total Hours as its own `quantity`, UOM, Rate, Net Amount) except
Location, which isn't a field here at all -- it's looked up from the
matching Equipment Timesheet Detail row (same Timesheet + Equipment +
Vehicle Number -- the same pairing this app already treats as a hired
unit's own identity) for that row's own Cost Center.

"SRVNo"/"Net SRVAmount" are the Hiring Receipt's own name and this row's
net_amount -- "SRV" (Service Receipt Voucher) is this app's name for a
Hiring Receipt.
"""

import frappe
from frappe import _
from frappe.utils import flt, formatdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set From Date and To Date"))

	columns = get_columns()
	data = get_data(filters)
	message = get_message(filters)
	return columns, data, message


def get_data(filters):
	conditions = [
		"hr.docstatus = 1",
		"hrt.service_from <= %(to_date)s",
		"hrt.service_to >= %(from_date)s",
	]
	values = {"from_date": filters.from_date, "to_date": filters.to_date}

	if filters.get("vendor"):
		conditions.append("hr.hiring_contract in (select name from `tabHiring Contract` where vendor = %(vendor)s)")
		values["vendor"] = filters.vendor

	if filters.get("hiring_contract"):
		conditions.append("hr.hiring_contract = %(hiring_contract)s")
		values["hiring_contract"] = filters.hiring_contract

	if filters.get("cost_center"):
		conditions.append("etd.cost_center = %(cost_center)s")
		values["cost_center"] = filters.cost_center

	condition_str = " and ".join(conditions)

	rows = frappe.db.sql(
		f"""
		select
			hrt.timesheet as timesheet_no,
			hr.hiring_contract as contract_no,
			hr.vendor_name as vendor_name,
			hrt.equipment_description as description,
			ifnull(hrt.cost_center, etd.cost_center) as location,
			hrt.service_from as service_from,
			hrt.service_to as service_to,
			hrt.quantity as total_hours,
			hrt.uom as uom,
			hrt.rate as rate,
			hr.name as srv_no,
			hrt.net_amount as net_srv_amount
		from `tabHiring Receipt Timesheet` hrt
		inner join `tabHiring Receipt` hr on hr.name = hrt.parent
		left join `tabEquipment Timesheet Detail` etd
			on etd.parent = hrt.timesheet
			and (
				etd.name = hrt.timesheet_detail
				or (
					ifnull(hrt.timesheet_detail, '') = ''
					and etd.equipment = hrt.equipment
					and etd.vehicle_number = hrt.vehicle_number
				)
			)
		where {condition_str}
		order by hr.name, hrt.idx
		""",
		values,
		as_dict=True,
	)

	data = []
	total_hours = 0.0
	total_net_amount = 0.0
	for row in rows:
		row.total_hours = flt(row.total_hours, 3)
		row.net_srv_amount = flt(row.net_srv_amount, 3)
		total_hours += row.total_hours
		total_net_amount += row.net_srv_amount
		data.append(row)

	if data:
		data.append({})
		data.append({
			"description": _("Grand Total"),
			"total_hours": flt(total_hours, 3),
			"net_srv_amount": flt(total_net_amount, 3),
		})

	return data


def get_message(filters):
	period = f"{formatdate(filters.from_date, 'dd-MMM-yyyy')} - To: {formatdate(filters.to_date, 'dd-MMM-yyyy')}"
	return f"""
		<div style="text-align:center; margin-bottom:8px;">
			<div style="font-weight:bold;">{_("TIME SHEET REPORT")}</div>
			<div>{_("From")}: {period}</div>
		</div>
	"""


def get_columns():
	return [
		{"label": _("Time Sheet No"), "fieldname": "timesheet_no", "fieldtype": "Link", "options": "Equipment Timesheet", "width": 140},
		{"label": _("Contract No"), "fieldname": "contract_no", "fieldtype": "Link", "options": "Hiring Contract", "width": 130},
		{"label": _("Vendor Name"), "fieldname": "vendor_name", "fieldtype": "Data", "width": 160},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 180},
		{"label": _("Location"), "fieldname": "location", "fieldtype": "Link", "options": "Cost Center", "width": 120},
		{"label": _("From"), "fieldname": "service_from", "fieldtype": "Date", "width": 100},
		{"label": _("To"), "fieldname": "service_to", "fieldtype": "Date", "width": 100},
		{"label": _("Total Hours"), "fieldname": "total_hours", "fieldtype": "Float", "width": 100},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 90},
		{"label": _("Rate"), "fieldname": "rate", "fieldtype": "Currency", "width": 100},
		{"label": _("SRVNo"), "fieldname": "srv_no", "fieldtype": "Link", "options": "Hiring Receipt", "width": 140},
		{"label": _("Net SRVAmount"), "fieldname": "net_srv_amount", "fieldtype": "Currency", "width": 130},
	]
