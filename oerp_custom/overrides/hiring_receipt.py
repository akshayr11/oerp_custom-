# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Hiring Receipt: multiple Equipment Timesheets rolled up against one
Hiring Contract for one service month, approved by Transport, then
auto-creating a submitted Purchase Receipt against that contract's PO.

Quantity conversion (the whole point of this doctype existing separately
from the timesheet) depends on the contract item's own billing frequency:

    Daily   -> Days Worked (days with any hours logged), unchanged
    Yearly  -> Days Worked / days in that calendar year
    Hourly  -> that equipment's own Normal + Overtime hours for the period
               (days don't apply to an hourly rate at all)
    Monthly -> a different, hours-driven model (see below) — everything
               else stays the simple day-based model above.

Monthly billing model: the contract's Rate is for one full month on hire. The full
rate is paid for the share of the month the timesheet covers; hours short of the
daily cap are not pro-rated away -- they show up as Breakdown Hours on the timesheet
and come off once, at the contract's Deduction Rate:

    Quantity    = days in the timesheet period / days in the month, UOM Month
                  (1 for a full month; 0 for an Idle / Off / De-hired / Overtime row)
    Amount      = Monthly Rate x Quantity (e.g. 780 x 1 = 780)
    Hourly Rate = Monthly Rate / (daily cap x days in month), reference only
    OT Amount   = OT Hours x OT Rate (Vendor Contract's OT Rate, editable)
    Deduction   = Breakdown Hours x Deduction Rate (Vendor Contract's, editable);
                  with no Deduction Rate it's entered by the user directly
    Net Amount  = Amount + OT Amount - Deduction (e.g. 780 + 0 - 40 x 3.45 = 642)
                  -- this, not Amount, is what VAT is based on.
    VAT Amount  = Net Amount x the item's VAT rate
    Net Amount (Incl. VAT) = Net Amount + VAT Amount

The header rolls up all four figures across rows (HiringReceipt.
calculate_totals): Total Amount, Total OT Amount, Total Deduction, Net
Amount, then Total VAT Amount and Grand Total on top of Net Amount.

A vehicle used in more than one cost center in the month is on the timesheet once per cost
center, each row with its own From / To Date. The receipt then has a row per timesheet row
(timesheet_detail), with that row's cost center, days and hours: a Monthly rate is paid for
each row's share of the month (10/31 and 21/31), and its Purchase Receipt line is booked to
that cost center.

At Purchase Receipt time a Monthly row goes across as qty = its Quantity (share of the
month), rate = Monthly Rate, uom = a real "Month" UOM record (created on first use --
see _ensure_uom). qty and stock_qty carry a Property Setter raising their precision
to 6 (Purchase Receipt Item's own default falls back to System Settings'
float_precision, 3 on this site).

The PR's own qty x rate therefore only ever reflects each row's own Amount,
not its Net Amount — OT Amount, Deduction and Net Amount are carried across
as their own custom fields on each Purchase Receipt Item row instead
(custom_total_amount, custom_ot_amount, custom_deduction_amount,
custom_net_amount — one set per equipment, not blended into a single
header total), copied straight from that equipment's own Hiring Receipt
row. The header's own custom_total_amount is still the simple sum across
rows (hr.total_amount), for a quick top-line figure.

VAT of a Purchase Order row: the Item Tax Template on its Vendor Contract item (filled from the
contract's VAT Applicable; blank = no VAT), set again on every save of a draft receipt.

VAT of a Hiring Contract row: a simplified version of ERPNext's own Item Tax Template resolution
(erpnext.stock.get_item_details.get_item_tax_template) — checks the item's
own Item Tax Template first, then its Item Group's, for one matching the
PO's company, and sums that template's tax rates. Doesn't walk the full
Item Group ancestor chain the core resolver does; covers the common case of
a template set directly on the item or its immediate group.
"""

import calendar

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt, getdate

from oerp_custom.overrides.hiring_vehicle import (
	find_timesheet_unit,
	find_unit,
	get_contract_units,
	get_po_contract_units,
	norm,
	unit_label,
)

from oerp_custom.oerp_custom.doctype.equipment_timesheet.equipment_timesheet import NOT_BILLABLE_STATUSES

DAY_FIELDS = [f"day_{d}" for d in range(1, 32)]
MONTH_NUM = {
	"January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
	"July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12,
}


# ---------------------------------------------------------------------------
# Link field queries
# ---------------------------------------------------------------------------


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def timesheet_query(doctype, txt, searchfield, start, page_len, filters):
	"""Approved timesheets against this contract and service month/year,
	backing the Timesheet Link inside the Hiring Receipt grid.
	"""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	hiring_contract = filters.get("hiring_contract")
	purchase_order = filters.get("purchase_order")
	month = filters.get("service_month")
	year = filters.get("service_year")

	if not ((hiring_contract or purchase_order) and month and year):
		return []

	source_field = "hiring_contract" if hiring_contract else "purchase_order"
	source_value = hiring_contract or purchase_order

	return frappe.db.sql(
		f"""
		select name, month
		from `tabEquipment Timesheet`
		where {source_field} = %(source_value)s
		  and docstatus = 1
		  and workflow_state = 'Approved'
		  and month(service_from_date) = %(month_num)s
		  and year(service_from_date) = %(year)s
		  and name like %(txt)s
		order by name
		limit %(start)s, %(page_len)s
		""",
		{
			"source_value": source_value,
			"month_num": MONTH_NUM.get(month),
			"year": year,
			"txt": f"%{txt}%",
			"start": start,
			"page_len": page_len,
		},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def equipment_in_timesheet_query(doctype, txt, searchfield, start, page_len, filters):
	"""Equipment present in the selected timesheet's own detail rows."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	timesheet = filters.get("timesheet")
	if not timesheet:
		return []

	return frappe.db.sql(
		"""
		select distinct equipment, equipment_name, vehicle_number
		from `tabEquipment Timesheet Detail`
		where parent = %(timesheet)s and parenttype = 'Equipment Timesheet'
		  and (equipment like %(txt)s or equipment_name like %(txt)s or vehicle_number like %(txt)s)
		order by equipment, vehicle_number
		limit %(start)s, %(page_len)s
		""",
		{"timesheet": timesheet, "txt": f"%{txt}%", "start": start, "page_len": page_len},
	)


# ---------------------------------------------------------------------------
# Row detail lookup (fired when a row's Equipment is set)
# ---------------------------------------------------------------------------


def get_timesheet_row(ts, equipment, vehicle_number=None, timesheet_detail=None):
	"""The Equipment Timesheet row a receipt row is for: by its row name, else the unit's only row."""
	if timesheet_detail:
		row = next((r for r in ts.details if r.name == timesheet_detail), None)
		if not row or row.equipment != equipment:
			frappe.throw(
				_("{0} is no longer on timesheet {1}: remove the row and fetch the timesheet again.").format(
					frappe.bold(unit_label(None, equipment, vehicle_number)), ts.name
				)
			)
		return row
	rows = [r for r in ts.details if r.equipment == equipment]
	if vehicle_number:
		rows = [r for r in rows if norm(r.vehicle_number) == norm(vehicle_number)]
	if len(rows) > 1 and len({norm(r.vehicle_number) for r in rows}) == 1:
		frappe.throw(
			_(
				"{0} is on timesheet {1} once per cost center ({2}). Use Get Items From > Timesheets to "
				"add a row for each."
			).format(
				frappe.bold(unit_label(rows[0].equipment_name, equipment, rows[0].vehicle_number)),
				ts.name,
				", ".join(r.cost_center or "-" for r in rows),
			)
		)
	return find_timesheet_unit(ts.details, equipment, vehicle_number, ts.name)


@frappe.whitelist()
def get_row_details(
	timesheet, equipment, vehicle_number=None, hiring_contract=None, purchase_order=None, timesheet_detail=None
):
	"""The receipt row of a timesheet row: a unit (equipment + Vehicle Reg. No.) for its cost center's days."""
	ts = frappe.get_doc("Equipment Timesheet", timesheet)
	ts_row = get_timesheet_row(ts, equipment, vehicle_number, timesheet_detail)
	# the row's own days: the whole period, or its From / To Date when the vehicle is split
	service_from, service_to = ts.row_period(ts_row)

	vendor_contract = None
	if purchase_order:
		contract_row = find_unit(get_po_contract_units(purchase_order), equipment, ts_row.vehicle_number, purchase_order)
		vendor_contract = contract_row.vendor_contract
		threshold_doctype, threshold_name = "Vendor Contract", vendor_contract
	else:
		contract_row = find_unit(get_contract_units(hiring_contract), equipment, ts_row.vehicle_number, hiring_contract)
		threshold_doctype, threshold_name = "Hiring Contract", hiring_contract

	billing_frequency = contract_row.frequency or "Daily"
	days_worked = sum(1 for f in DAY_FIELDS if flt(ts_row.get(f)) > 0)

	monthly_rate = 0
	if billing_frequency == "Monthly":
		# Full monthly rate for the share of the month on hire (the timesheet's period);
		# short hours are not pro-rated away here -- they come off as Deduction instead
		# (Breakdown Hours x Deduction Rate), so they're never cut twice.
		threshold = get_operational_hours(threshold_doctype, threshold_name)
		monthly_rate = flt(contract_row.rate)
		rate = monthly_hourly_rate(monthly_rate, ts.service_from_date, threshold)  # reference only
		uom = "Month"
		quantity = 0 if ts_row.status in NOT_BILLABLE_STATUSES else _month_fraction(service_from, service_to)
		amount = flt(monthly_rate) * flt(quantity)
	else:
		uom = contract_row.uom
		rate = flt(contract_row.rate)
		quantity = _convert_qty(days_worked, billing_frequency, ts.service_from_date, ts_row)
		amount = flt(rate) * flt(quantity)

	# Hiring Contract has no OT Rate / Deduction field to fetch from (Equipment
	# Timesheet carries no amounts, only hours) — both start blank there, unchanged
	# from before. A PO-sourced row's Vendor Contract carries header-level ot_rate /
	# deduction_rate, used here as-is as the row's starting default (still editable).
	if vendor_contract:
		ot_rate, deduction_rate = frappe.db.get_value(
			"Vendor Contract", vendor_contract, ["ot_rate", "deduction_rate"]
		) or (0, 0)
		ot_rate = flt(ot_rate)
		deduction_rate = flt(deduction_rate)
	else:
		ot_rate = 0
		deduction_rate = 0
	# Deduction Rate is per breakdown hour, same shape as OT Rate per overtime hour.
	deduction_amount = flt(ts_row.breakdown_hours) * deduction_rate
	# OT Amount/Net Amount/VAT are kept in sync by HiringReceipt.calculate_row_amounts()
	# on every save; computed here too so a nonzero OT Rate default isn't shown
	# alongside a stale OT Amount of 0 before the row is first saved.
	ot_amount = flt(ts_row.overtime_hours) * ot_rate
	net_amount = amount + ot_amount - deduction_amount

	company = _get_company(hiring_contract=hiring_contract, purchase_order=purchase_order)
	vat_rate = get_vat_rate(equipment, company, contract_row if vendor_contract else None)
	vat_amount = net_amount * vat_rate / 100 if vat_rate else 0

	return {
		"vehicle_number": ts_row.vehicle_number,
		"cost_center": ts_row.cost_center,
		"timesheet_detail": ts_row.name,
		"equipment_description": unit_label(ts_row.equipment_name, equipment, ts_row.vehicle_number),
		"uom": uom,
		"billing_frequency": billing_frequency,
		"monthly_rate": monthly_rate,
		"rate": rate,
		"service_from": service_from,
		"service_to": service_to,
		"normal_hours": flt(ts_row.normal_hours),
		"overtime_hours": flt(ts_row.overtime_hours),
		"breakdown_hours": flt(ts_row.breakdown_hours),
		"days_worked": days_worked,
		"quantity": quantity,
		"amount": amount,
		"ot_rate": ot_rate,
		"ot_amount": ot_amount,
		"deduction_rate": deduction_rate,
		"deduction_amount": deduction_amount,
		"net_amount": net_amount,
		"vat_rate": vat_rate,
		"vat_amount": vat_amount,
		"net_amount_incl_vat": net_amount + vat_amount,
	}


@frappe.whitelist()
def get_timesheets_for_period(service_month, service_year, hiring_contract=None, purchase_order=None):
	"""Every Approved timesheet against this contract (or Purchase Order) for this service
	month/year, with every one of its equipment rows already resolved — backs the "Get
	Timesheets" button, so the user doesn't have to add each timesheet/equipment pair one at
	a time through the grid.
	"""
	source_field = "hiring_contract" if hiring_contract else "purchase_order"
	source_value = hiring_contract or purchase_order

	timesheets = frappe.db.sql(
		f"""
		select name
		from `tabEquipment Timesheet`
		where {source_field} = %(source_value)s
		  and docstatus = 1
		  and workflow_state = 'Approved'
		  and month(service_from_date) = %(month_num)s
		  and year(service_from_date) = %(year)s
		order by name
		""",
		{
			"source_value": source_value,
			"month_num": MONTH_NUM.get(service_month),
			"year": service_year,
		},
		as_dict=True,
	)

	rows = []
	for ts in timesheets:
		ts_doc = frappe.get_doc("Equipment Timesheet", ts.name)
		for detail in ts_doc.details:
			details = get_row_details(
				timesheet=ts.name,
				equipment=detail.equipment,
				vehicle_number=detail.vehicle_number,
				hiring_contract=hiring_contract,
				purchase_order=purchase_order,
				timesheet_detail=detail.name,
			)
			rows.append({"timesheet": ts.name, "equipment": detail.equipment, **details})
	return rows


def _month_fraction(service_from_date, service_to_date):
	"""Share of the month the timesheet period covers: 1 for a full month, 16/31 from the 16th."""
	start = getdate(service_from_date)
	end = getdate(service_to_date) if service_to_date else start
	days_in_month = calendar.monthrange(start.year, start.month)[1]
	days = (end - start).days + 1
	return flt(min(max(days, 0), days_in_month) / days_in_month, 6)


def get_operational_hours(doctype, name):
	"""The contract's Total Operational Hours (normal hours per day); Monthly rows can't get an
	hourly rate (or OT / Breakdown split) without it."""
	hours = flt(frappe.db.get_value(doctype, name, "total_operational_hours")) if name else 0
	if hours <= 0:
		frappe.throw(
			_(
				"{0} has no Total Operational Hours (normal hours per day), so the Hourly Rate can't be "
				"calculated. Set it on the contract, then save again."
			).format(frappe.get_desk_link(doctype, name) if name else _(doctype)),
			title=_("Total Operational Hours Missing"),
		)
	return hours


def monthly_hourly_rate(monthly_rate, service_from_date, daily_hours):
	"""Monthly Rate / (normal hours per day x days in the month)."""
	capacity_hours = _month_capacity_hours(service_from_date, daily_hours)
	return flt(flt(monthly_rate) / capacity_hours, 6) if capacity_hours else 0


def get_row_operational_hours(doc, row, cache):
	"""Total Operational Hours of the contract a Hiring Receipt row's unit belongs to."""
	if doc.hiring_contract:
		doctype, name = "Hiring Contract", doc.hiring_contract
	else:
		if "units" not in cache:
			cache["units"] = get_po_contract_units(doc.purchase_order)
		unit = find_unit(cache["units"], row.equipment, row.get("vehicle_number"), doc.purchase_order, throw=False)
		doctype, name = "Vendor Contract", unit.vendor_contract if unit else None
	if (doctype, name) not in cache:
		cache[(doctype, name)] = get_operational_hours(doctype, name)
	return cache[(doctype, name)]


@frappe.whitelist()
def get_contract_details(purchase_order=None, hiring_contract=None):
	"""Header contract details of a Hiring Receipt. Hiring Contract: its own fields. Purchase
	Order: the Vendor Contract(s) its rows come from -- Contract Value is their total value."""
	if hiring_contract:
		return frappe.db.get_value(
			"Hiring Contract",
			hiring_contract,
			["vendor_name", "payment_term", "contract_start_date", "contract_end_date", "contract_value"],
			as_dict=True,
		) or {}
	if not purchase_order:
		return {}

	contracts = sorted({u.vendor_contract for u in get_po_contract_units(purchase_order) if u.vendor_contract})
	if not contracts:
		return {}
	rows = frappe.get_all(
		"Vendor Contract",
		filters={"name": ("in", contracts)},
		fields=["vendor_name", "payment_term", "contract_start_date", "contract_end_date", "contract_value"],
	)
	return {
		"vendor_name": rows[0].vendor_name,
		"payment_term": rows[0].payment_term,
		"contract_start_date": min((r.contract_start_date for r in rows if r.contract_start_date), default=None),
		"contract_end_date": max((r.contract_end_date for r in rows if r.contract_end_date), default=None),
		"contract_value": sum(flt(r.contract_value) for r in rows),
	}


def _month_capacity_hours(service_from_date, daily_threshold):
	d = getdate(service_from_date)
	days_in_month = calendar.monthrange(d.year, d.month)[1]
	return flt(daily_threshold) * days_in_month


def _convert_qty(days_worked, billing_frequency, service_from_date, ts_row):
	if billing_frequency == "Daily":
		return days_worked

	if billing_frequency == "Yearly":
		d = getdate(service_from_date)
		days_in_year = 366 if calendar.isleap(d.year) else 365
		return flt(days_worked) / days_in_year

	if billing_frequency == "Hourly":
		return flt(ts_row.normal_hours) + flt(ts_row.overtime_hours)

	return days_worked


def get_vat_rate(item_code, company, contract_unit=None):
	"""VAT % of a receipt row. A Purchase Order row: its Vendor Contract item's Item Tax Template
	(set from the contract's VAT Applicable; none = no VAT). A Hiring Contract row: the item's."""
	if contract_unit is not None:
		return _template_rate(contract_unit.get("item_tax_template"), company)
	return _get_item_vat_rate(item_code, company) if company else 0


def get_row_vat_rate(purchase_order, equipment, vehicle_number, company):
	"""VAT % of a Purchase Order receipt row from its Vendor Contract item (None: no such unit)."""
	unit = find_unit(get_po_contract_units(purchase_order), equipment, vehicle_number, purchase_order, throw=False)
	return None if unit is None else get_vat_rate(equipment, company, unit)


def _template_rate(template, company):
	if not template:
		return 0
	template_company = frappe.db.get_value("Item Tax Template", template, "company")
	if template_company and company and template_company != company:
		return 0
	return sum(flt(r) for r in frappe.get_all("Item Tax Template Detail", filters={"parent": template}, pluck="tax_rate"))


def _get_item_vat_rate(item_code, company):
	template = frappe.db.get_value(
		"Item Tax", {"parent": item_code, "parenttype": "Item"}, "item_tax_template"
	)
	if not template:
		item_group = frappe.db.get_value("Item", item_code, "item_group")
		if item_group:
			template = frappe.db.get_value(
				"Item Tax", {"parent": item_group, "parenttype": "Item Group"}, "item_tax_template"
			)
	return _template_rate(template, company)


@frappe.whitelist()
def get_company(hiring_contract=None, purchase_order=None):
	"""Company shown on an Equipment Timesheet / Hiring Receipt: the Purchase Order's, or for a
	Hiring Contract the company of its Fleet Hiring Request's cost center."""
	if not (hiring_contract or purchase_order):
		return None
	return _get_company(hiring_contract=hiring_contract, purchase_order=purchase_order)


def _get_company(hiring_contract=None, purchase_order=None):
	if purchase_order:
		# Purchase Order already carries its own Company directly -- no Fleet
		# Hiring Request / Cost Center chain to walk for this path.
		return frappe.db.get_value("Purchase Order", purchase_order, "company")
	fleet_hiring_request = frappe.db.get_value("Hiring Contract", hiring_contract, "fleet_hiring_request")
	if not fleet_hiring_request:
		return None
	cost_center = frappe.db.get_value("Fleet Hiring Request", fleet_hiring_request, "cost_center")
	return cost_center and frappe.db.get_value("Cost Center", cost_center, "company")


# ---------------------------------------------------------------------------
# Purchase Receipt creation (on submit)
# ---------------------------------------------------------------------------


def create_purchase_receipt(hiring_receipt_name):
	hr = frappe.get_doc("Hiring Receipt", hiring_receipt_name)

	# PO-sourced: the Purchase Order is already known directly. Hiring Contract-sourced:
	# resolved through the contract's own Fleet Hiring Request, as before.
	po_name = hr.purchase_order or _get_linked_purchase_order(hr.hiring_contract)
	if not po_name:
		frappe.throw(
			_("No submitted Purchase Order was found for contract {0} — cannot create a Purchase Receipt.").format(
				frappe.bold(hr.hiring_contract)
			)
		)

	# PO lines by item + Vehicle Reg. No., else item + description, else by item when unique
	fields = ["item_code", "name", "description", "uom"]
	if frappe.get_meta("Purchase Order Item").has_field("custom_reg_no"):
		fields.append("custom_reg_no")
	po_items = frappe.get_all("Purchase Order Item", filters={"parent": po_name}, fields=fields)
	po_items_by_reg_no = {(d.item_code, norm(d.get("custom_reg_no"))): d for d in po_items if d.get("custom_reg_no")}
	po_items_by_unit = {(d.item_code, frappe.utils.strip_html(d.description or "").strip()): d for d in po_items}
	po_item_count = {}
	for d in po_items:
		po_item_count[d.item_code] = po_item_count.get(d.item_code, 0) + 1
	po_items_by_item_code = {d.item_code: d for d in po_items if po_item_count[d.item_code] == 1}

	def set_missing_values(source, target):
		# get_mapped_doc copies over any field the source and target share
		# by name — Purchase Order and Purchase Receipt both have their own
		# separate workflow_state, so without this a fresh PR would start
		# pre-set to whatever state the PO ended up in (e.g. "Approved"),
		# which its own workflow then rejects as an invalid transition from
		# a document that's supposed to still be new/Draft.
		target.workflow_state = None
		target.supplier_delivery_note = hr.name
		target.custom_hiring_receipt = hr.name
		target.custom_total_amount = hr.total_amount
		target.run_method("set_missing_values")
		target.run_method("calculate_taxes_and_totals")

	pr = get_mapped_doc(
		"Purchase Order",
		po_name,
		{
			"Purchase Order": {
				"doctype": "Purchase Receipt",
				"validation": {"docstatus": ["=", 1]},
			},
		},
		None,
		set_missing_values,
	)

	# Drop the PO's own (unreceived) rows — this receipt is built entirely
	# from the voucher's rows instead, so the quantities match exactly what
	# was approved on the voucher, not "whatever is still outstanding on
	# the PO".
	pr.items = []

	for row in hr.timesheets:
		po_item = (
			po_items_by_reg_no.get((row.equipment, norm(row.get("vehicle_number"))))
			or po_items_by_unit.get((row.equipment, (row.equipment_description or "").strip()))
			or po_items_by_item_code.get(row.equipment)
		)
		line = _pr_line_values(
			row,
			hiring_contract=hr.hiring_contract,
			purchase_order=hr.purchase_order,
			# a Monthly PO line's qty is in months whatever its UOM is called ("Month", "Monthly")
			po_uom=po_item.uom if po_item and row.billing_frequency == "Monthly" else None,
		)
		# Each PR line is linked to its PO line (received qty on the PO, and required by the PR
		# validation). ERPNext requires the same UOM on both, so a line whose UOM differs from
		# the PO line's (e.g. a Monthly row against a PO raised in "Nos") stays unlinked.
		po_item_name = po_item.name if po_item and po_item.uom == line["uom"] else None
		pr.append(
			"items",
			{
				"item_code": row.equipment,
				"item_name": row.equipment_description,
				"description": row.equipment_description,
				"uom": line["uom"],
				"qty": line["qty"],
				"stock_qty": line["qty"],
				"rate": line["rate"],
				"purchase_order": po_name,
				"purchase_order_item": po_item_name,
				"schedule_date": row.service_to,
				# the timesheet row's cost center (a vehicle split between cost centers: one line each)
				**({"cost_center": row.cost_center} if row.get("cost_center") else {}),
				"custom_total_amount": row.amount,
				"custom_ot_amount": row.ot_amount,
				"custom_deduction_amount": row.deduction_amount,
				"custom_net_amount": row.net_amount,
				"custom_vat_amount": row.vat_amount,
				"custom_net_amount_with_vat": row.net_amount_incl_vat,
			},
		)

	pr.insert(ignore_permissions=True)
	pr.submit()
	return pr.name


def _pr_line_values(row, hiring_contract=None, purchase_order=None, po_uom=None):
	"""Daily/Yearly/Hourly rows carry their voucher Quantity/Rate across
	unchanged. A Monthly row's voucher values are in hours (see the module
	docstring), so this converts them back to the contract's actual
	monthly rate and a Normal-Hours-only month-fraction quantity — OT
	Amount/Deduction never appear here, they're on the Purchase Receipt's
	own header fields instead (see create_purchase_receipt).
	"""
	if row.billing_frequency != "Monthly":
		return {"uom": row.uom, "qty": flt(row.quantity), "rate": flt(row.rate)}

	# Monthly: the row is already in months -- Quantity = share of the month on hire,
	# Monthly Rate = the contract's rate (OT / Deduction travel in their own custom fields).
	# the PO line's own month UOM when there is one, so the line links to it
	uom = po_uom or _ensure_uom("Month")
	_ensure_fraction_friendly_stock_uom(row.equipment, uom)

	return {"uom": uom, "qty": flt(row.quantity, 6), "rate": flt(row.monthly_rate)}


def _ensure_uom(uom_name):
	if not frappe.db.exists("UOM", uom_name):
		frappe.get_doc({"doctype": "UOM", "uom_name": uom_name, "must_be_whole_number": 0}).insert(
			ignore_permissions=True
		)
	return uom_name


def _ensure_fraction_friendly_stock_uom(item_code, uom_name):
	"""A Monthly row's PR quantity is a month fraction (e.g. 0.95) — if the
	item's own Stock UOM enforces whole numbers (ERPNext's "Nos" default
	does), receipting a fraction against it fails validation regardless of
	the transaction UOM used. Only safe to repoint at this item's own Stock
	UOM when it has no stock ledger history yet (true for any equipment
	that hasn't been through a stock-tracked movement, which is the normal
	case for hired-out, non-stock equipment) — otherwise this would risk
	corrupting existing valuation, so it throws instead of guessing.
	"""
	current_stock_uom = frappe.db.get_value("Item", item_code, "stock_uom")
	if current_stock_uom == uom_name:
		return
	if not frappe.db.get_value("UOM", current_stock_uom, "must_be_whole_number"):
		return
	if frappe.db.exists("Stock Ledger Entry", {"item_code": item_code}):
		frappe.throw(
			_(
				"{0}'s Stock UOM is {1}, which only allows whole numbers — Monthly billing needs "
				"fractional quantities. Change its Stock UOM to a fraction-friendly unit (e.g. {2}) "
				"manually; this couldn't be done automatically because the item already has stock "
				"ledger history."
			).format(frappe.bold(item_code), frappe.bold(current_stock_uom), frappe.bold(uom_name))
		)
	frappe.db.set_value("Item", item_code, "stock_uom", uom_name)

	# A raw db.set_value bypasses Item's own controller, which is what
	# normally keeps the UOM Conversion Detail child table (its "UOMs"
	# grid) in sync with Stock UOM — ERPNext's own item-detail/price
	# lookups expect the transaction UOM to appear there, so it's added
	# directly here too (conversion factor 1: it's now the stock UOM).
	if not frappe.db.exists("UOM Conversion Detail", {"parenttype": "Item", "parent": item_code, "uom": uom_name}):
		frappe.get_doc(
			{
				"doctype": "UOM Conversion Detail",
				"parent": item_code,
				"parenttype": "Item",
				"parentfield": "uoms",
				"uom": uom_name,
				"conversion_factor": 1,
			}
		).insert(ignore_permissions=True)


def _get_linked_purchase_order(hiring_contract):
	fleet_hiring_request = frappe.db.get_value("Hiring Contract", hiring_contract, "fleet_hiring_request")
	if not fleet_hiring_request:
		return None
	return frappe.db.get_value(
		"Purchase Order",
		{"custom_reference_hiring_request": fleet_hiring_request, "docstatus": 1},
		"name",
	)
