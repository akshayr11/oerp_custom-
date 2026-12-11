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

Monthly billing model: the contract's Rate is for one full month's normal
running (e.g. 1500 for September's 300 "normal" hours = 30 days x a 10hr/day
cap from the Hiring Contract's Total Operational Hours). Normal running and
Overtime are billed at two different rates, not blended into one quantity:

    Rate        = contract Rate / that month's capacity hours, rounded to 6
                  decimal places — the "rate" field's own Currency precision
                  (6) — not the coarser 4 used earlier, so Amount below is
                  computed from as exact a rate as the field can even hold
                  (e.g. 1450 / 300 = 4.833333, not 4.8333)
    Quantity    = Normal + OT hours, shown for reference only (the UOM here
                  is Hourly) — it is NOT what Amount is based on
    Amount      = Normal Hours x (6-decimal) Rate only (e.g. 270 x 4.833333 =
                  1304.99991) — Overtime is deliberately excluded here
    OT Rate     = PO-sourced: the Vendor Contract's OT Rate (still editable);
                  Hiring Contract-sourced: entered by the user
    OT Amount   = OT Hours x OT Rate (e.g. 5 x 6 = 30)
    Deduction   = Breakdown Hours x Deduction Rate (PO-sourced: Deduction
                  Rate from the Vendor Contract); with no Deduction Rate
                  it's entered by the user directly on the row
    Net Amount  = Amount + OT Amount - Deduction (e.g. 1304.99991 + 30 - 0 =
                  1334.99991) — this, not Amount, is what VAT is based on.
    VAT Amount  = Net Amount x the item's VAT rate (e.g. 5% of 1334.99991 =
                  66.7499955)
    Net Amount (Incl. VAT) = Net Amount + VAT Amount (e.g. 1334.99991 +
                  66.7499955 = 1401.7499055) — row-level only, shown for
                  reference; the header's own Grand Total is the rollup.

The header rolls up all four figures across rows (HiringReceipt.
calculate_totals): Total Amount, Total OT Amount, Total Deduction, Net
Amount, then Total VAT Amount and Grand Total on top of Net Amount.

At Purchase Receipt time: qty = Normal Hours / that month's capacity hours
(a month fraction, e.g. 285/300 = 0.95 — OT hours are excluded from this
conversion the same way they're excluded from Amount), rate = the
contract's original monthly Rate (e.g. 1500), uom = a real "Month" UOM
record (created on first use — see _ensure_uom). qty and stock_qty carry a
Property Setter raising their precision to 6 (Purchase Receipt Item's own
default falls back to System Settings' float_precision, 3 on this site —
nowhere near enough for a fraction like 0.966666..., which would otherwise
get silently rounded to 0.967 before it's even saved).

The PR's own qty x rate therefore only ever reflects each row's own Amount,
not its Net Amount — OT Amount, Deduction and Net Amount are carried across
as their own custom fields on each Purchase Receipt Item row instead
(custom_total_amount, custom_ot_amount, custom_deduction_amount,
custom_net_amount — one set per equipment, not blended into a single
header total), copied straight from that equipment's own Hiring Receipt
row. The header's own custom_total_amount is still the simple sum across
rows (hr.total_amount), for a quick top-line figure.

VAT: a simplified version of ERPNext's own Item Tax Template resolution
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
	unit_label,
)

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


@frappe.whitelist()
def get_row_details(timesheet, equipment, vehicle_number=None, hiring_contract=None, purchase_order=None):
	"""The receipt row of a unit (equipment + Vehicle Reg. No.) of the timesheet."""
	ts = frappe.get_doc("Equipment Timesheet", timesheet)
	ts_row = find_timesheet_unit(ts.details, equipment, vehicle_number, timesheet)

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
		threshold = flt(frappe.db.get_value(threshold_doctype, threshold_name, "total_operational_hours"))
		capacity_hours = _month_capacity_hours(ts.service_from_date, threshold)
		quantity = flt(ts_row.normal_hours) + flt(ts_row.overtime_hours)
		monthly_rate = flt(contract_row.rate)
		# Full precision here, not rounded early — the "rate" field's own
		# Currency precision (6) is what actually caps it on save, so Amount
		# below is computed from as exact a rate as that allows.
		rate = flt(monthly_rate / capacity_hours, 6) if capacity_hours else 0
		uom = "Hour"
		amount = flt(ts_row.normal_hours) * flt(rate)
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
	vat_rate = _get_item_vat_rate(equipment, company) if company else 0
	vat_amount = net_amount * vat_rate / 100 if vat_rate else 0

	return {
		"vehicle_number": ts_row.vehicle_number,
		"equipment_description": unit_label(ts_row.equipment_name, equipment, ts_row.vehicle_number),
		"uom": uom,
		"billing_frequency": billing_frequency,
		"monthly_rate": monthly_rate,
		"rate": rate,
		"service_from": ts.service_from_date,
		"service_to": ts.service_to_date,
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
			)
			rows.append({"timesheet": ts.name, "equipment": detail.equipment, **details})
	return rows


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
	if not template:
		return 0

	template_company = frappe.db.get_value("Item Tax Template", template, "company")
	if template_company and template_company != company:
		return 0

	rates = frappe.get_all("Item Tax Template Detail", filters={"parent": template}, pluck="tax_rate")
	return sum(flt(r) for r in rates)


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

	# PO lines by item + description (which carries the Vehicle Reg. No.), else by item when unique
	po_items = frappe.get_all(
		"Purchase Order Item", filters={"parent": po_name}, fields=["item_code", "name", "description"]
	)
	po_items_by_unit = {(d.item_code, frappe.utils.strip_html(d.description or "").strip()): d.name for d in po_items}
	po_item_count = {}
	for d in po_items:
		po_item_count[d.item_code] = po_item_count.get(d.item_code, 0) + 1
	po_items_by_item_code = {d.item_code: d.name for d in po_items if po_item_count[d.item_code] == 1}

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
		line = _pr_line_values(row, hiring_contract=hr.hiring_contract, purchase_order=hr.purchase_order)
		# A Monthly row's PR line is in "Month" units, which won't match
		# the PO item's own UOM (whatever real unit — e.g. "Nos" — the
		# contract was raised in) — ERPNext's PR-vs-PO validation enforces
		# UOM equality whenever purchase_order_item is set, so that
		# per-line reference is left out for Monthly rows. The parent
		# purchase_order link is kept either way for traceability.
		po_item_name = (
			po_items_by_unit.get((row.equipment, (row.equipment_description or "").strip()))
			or po_items_by_item_code.get(row.equipment)
			if row.billing_frequency != "Monthly"
			else None
		)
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


def _pr_line_values(row, hiring_contract=None, purchase_order=None):
	"""Daily/Yearly/Hourly rows carry their voucher Quantity/Rate across
	unchanged. A Monthly row's voucher values are in hours (see the module
	docstring), so this converts them back to the contract's actual
	monthly rate and a Normal-Hours-only month-fraction quantity — OT
	Amount/Deduction never appear here, they're on the Purchase Receipt's
	own header fields instead (see create_purchase_receipt).
	"""
	if row.billing_frequency != "Monthly":
		return {"uom": row.uom, "qty": flt(row.quantity), "rate": flt(row.rate)}

	if purchase_order:
		units = get_po_contract_units(purchase_order)
		unit = find_unit(units, row.equipment, row.get("vehicle_number"), purchase_order)
		threshold_doctype, threshold_name = "Vendor Contract", unit.vendor_contract
	else:
		unit = find_unit(get_contract_units(hiring_contract), row.equipment, row.get("vehicle_number"), hiring_contract)
		threshold_doctype, threshold_name = "Hiring Contract", hiring_contract

	contract_rate = unit.rate
	threshold = flt(frappe.db.get_value(threshold_doctype, threshold_name, "total_operational_hours"))
	capacity_hours = _month_capacity_hours(row.service_from, threshold)
	qty = flt(row.normal_hours) / capacity_hours if capacity_hours else flt(row.normal_hours)

	uom = _ensure_uom("Month")
	_ensure_fraction_friendly_stock_uom(row.equipment, uom)

	return {"uom": uom, "qty": qty, "rate": flt(contract_rate)}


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
