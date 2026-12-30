# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Equipment Timesheet.

Daily hours per equipment for the service period, entered as day_1..day_31
on each Equipment Timesheet Detail row. Per row, keyed off Status:

    * Working: each day's hours are split at the Hiring Contract's own
      "Total Operational Hours" field (the normal-hours-per-day cap) —
      anything up to it is Normal, anything above is Overtime, both summed
      across the period. On a Monthly-billed contract item specifically,
      the shortfall below the cap on days that fall short is *also* summed
      and recorded as Breakdown Hours (this is what lets a single month
      carry both Overtime and Breakdown at once — see the Service Receipt
      Voucher's hourly billing model for Monthly items). Non-Monthly
      contract items keep Breakdown Hours at 0 in Working status, same as
      before — nothing here changes for them.
    * Breakdown: the whole row's day total counts as Breakdown Hours
      instead (no Normal/OT split for that equipment this month).
    * Idle / Overtime / Off / De-hired: not billable at all — Normal, OT
      and Breakdown Hours all come out to 0 regardless of what's entered
      in the day fields, since none of these represents ordinary billable
      running time.

Purely an hours record — no rates, deductions or amounts live here at all;
that's all on the Hiring Receipt this timesheet later feeds into (see
oerp_custom.overrides.hiring_receipt).

A vehicle used in more than one cost center in the period goes on one row per
cost center, each with its own From Date / To Date (blank = the whole period).
A row counts only its own days, so the other row's days are not breakdown here.
The same vehicle can't be on two rows, or on two timesheets against the same
contract, for the same day (validate_row_dates, validate_no_duplicate_period),
so the same days can't get billed twice.

This is deliberately not the standard Frappe/ERPNext Timesheet doctype —
that's built around employee time logs against projects/tasks, not daily
per-vehicle hours against a hire contract with its own OT/breakdown rules.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, formatdate, getdate

DAY_FIELDS = [f"day_{d}" for d in range(1, 32)]
NOT_BILLABLE_STATUSES = {"Idle", "Overtime", "Off", "De-hired"}


class EquipmentTimesheet(Document):
	def before_insert(self):
		# the naming series starts with the company's abbreviation (.ABBR.)
		self.set_company()

	def validate(self):
		from oerp_custom.overrides.hiring_vehicle import validate_single_source

		validate_single_source(self)
		self.set_company()
		self.set_month_label()
		units = self.resolve_units()
		self.set_contract_units(units)
		self.validate_mobilized(units)
		self.set_traceability(units)
		self.validate_row_dates()
		self.calculate_hours(units)
		self.validate_no_duplicate_period()
		self.validate_rejection_remarks()

	def resolve_units(self):
		"""Hiring Contract Item rows (Hiring Contract-sourced) or Purchase Order Item rows
		resolved through their own custom_vendor_contract (Purchase Order-sourced) -- either
		way, each unit also carries its own contract's Total Operational Hours, since a
		PO-sourced timesheet's rows can in principle resolve to different Vendor Contracts.
		"""
		from oerp_custom.overrides.hiring_vehicle import get_contract_units, get_po_units_with_thresholds

		if self.hiring_contract:
			threshold = flt(frappe.db.get_value("Hiring Contract", self.hiring_contract, "total_operational_hours"))
			return [frappe._dict(u, total_operational_hours=threshold) for u in get_contract_units(self.hiring_contract)]

		if self.purchase_order:
			return get_po_units_with_thresholds(self.purchase_order)

		return []

	def set_traceability(self, units):
		"""Purchase-Order-sourced only: Vendor Contract + Blanket Order, purely for
		traceability -- never read back into any rate/hours calculation.
		"""
		if not self.purchase_order:
			self.vendor_contract = None
			self.blanket_order = None
			return

		self.vendor_contract = units[0]["vendor_contract"] if units else None
		self.blanket_order = frappe.db.get_value(
			"Purchase Order Item",
			{"parent": self.purchase_order, "blanket_order": ("is", "set")},
			"blanket_order",
		)

	def set_contract_units(self, units):
		"""Each row is a unit of the contract (equipment + Vehicle Reg. No.), once per timesheet."""
		from oerp_custom.overrides.hiring_vehicle import find_unit

		if not units:
			return
		source = self.hiring_contract or self.purchase_order
		for row in self.get("details") or []:
			if not row.equipment:
				continue
			unit = find_unit(units, row.equipment, row.vehicle_number, source)
			row.vehicle_number = unit.vehicle_number or row.vehicle_number
			if self.purchase_order and unit.get("cost_center") and not row.cost_center:
				# PO-sourced: the Purchase Order Item's cost center unless another one is chosen
				# (a vehicle split between cost centers)
				row.cost_center = unit.cost_center
			if not row.rate:
				row.rate = unit.rate

	def validate_mobilized(self, units):
		"""Vendor Contract equipment goes on a timesheet only when Mobilized in the Equipment
		Register, with a Reg No (oerp_custom.overrides.equipment_register)."""
		from oerp_custom.overrides.hiring_vehicle import find_unit

		if not self.purchase_order or not units:
			return
		for row in self.get("details") or []:
			if not row.equipment:
				continue
			unit = find_unit(units, row.equipment, row.vehicle_number, self.purchase_order, throw=False)
			if unit and unit.get("mobilized") is False:
				frappe.throw(
					_("Row {0}: {1} Mobilize it in the Equipment Register first.").format(row.idx, unit.not_mobilized_reason),
					title=_("Equipment Not Mobilized"),
				)
			if unit and unit.get("mobilized"):
				row.vehicle_number = unit.vehicle_number

	def throw_missing_operational_hours(self, row, unit):
		if self.hiring_contract:
			doctype, name = "Hiring Contract", self.hiring_contract
		else:
			doctype, name = "Vendor Contract", (unit or {}).get("vendor_contract") or self.vendor_contract
		frappe.throw(
			_(
				"Row {0}: {1} has no Total Operational Hours (normal hours per day), so OT and "
				"Breakdown hours can't be calculated. Set it on the contract and save this timesheet again."
			).format(row.idx, frappe.get_desk_link(doctype, name) if name else _(doctype)),
			title=_("Total Operational Hours Missing"),
		)

	def set_company(self):
		from oerp_custom.overrides.hiring_receipt import get_company

		self.company = get_company(hiring_contract=self.hiring_contract, purchase_order=self.purchase_order)

	def set_month_label(self):
		if self.service_from_date:
			self.month = getdate(self.service_from_date).strftime("%B %Y")

	def get_active_day_fields(self):
		"""Bound to the timesheet's own period length — a 30-day period's
		day_31 field doesn't represent a real day, so it must never be
		treated as "0 hours logged, so a full threshold's worth of
		breakdown deficit" the way an actually-worked-but-short day would.
		"""
		if not (self.service_from_date and self.service_to_date):
			return DAY_FIELDS
		period_days = (getdate(self.service_to_date) - getdate(self.service_from_date)).days + 1
		period_days = max(1, min(31, period_days))
		return DAY_FIELDS[:period_days]

	def row_period(self, row):
		"""The row's own days: its From / To Date, within the timesheet period."""
		start, end = getdate(self.service_from_date), getdate(self.service_to_date)
		if row.get("from_date"):
			start = max(start, getdate(row.from_date))
		if row.get("to_date"):
			end = min(end, getdate(row.to_date))
		return start, end

	def get_row_day_fields(self, row):
		"""day_N fields of the row's own days (day_1 = Service From)."""
		if not (self.service_from_date and self.service_to_date):
			return DAY_FIELDS
		start, end = self.row_period(row)
		first = (start - getdate(self.service_from_date)).days
		last = (end - getdate(self.service_from_date)).days
		return DAY_FIELDS[max(first, 0) : max(min(last + 1, len(self.get_active_day_fields())), 0)]

	def validate_row_dates(self):
		"""Each row's From / To Date inside the period, hours only on the row's own days, and the
		same vehicle not on two rows for the same day."""
		from oerp_custom.overrides.hiring_vehicle import unit_key, unit_label

		if not (self.service_from_date and self.service_to_date):
			return
		period_from, period_to = getdate(self.service_from_date), getdate(self.service_to_date)
		by_unit = {}
		for row in self.get("details") or []:
			label = frappe.bold(unit_label(row.equipment_name, row.equipment, row.vehicle_number))
			for field in ("from_date", "to_date"):
				if row.get(field) and not (period_from <= getdate(row.get(field)) <= period_to):
					frappe.throw(
						_("Row {0}: {1} {2} is outside the service period {3} to {4}.").format(
							row.idx, label, _(row.meta.get_label(field)), formatdate(period_from), formatdate(period_to)
						)
					)
			start, end = self.row_period(row)
			if start > end:
				frappe.throw(_("Row {0}: {1} From Date is after its To Date.").format(row.idx, label))
			own_days = set(self.get_row_day_fields(row))
			for day, field in enumerate(self.get_active_day_fields(), start=1):
				if field not in own_days and flt(row.get(field)):
					frappe.throw(
						_("Row {0}: {1} has hours on day {2} ({3}), outside its From / To Date.").format(
							row.idx, label, day, formatdate(add_days(period_from, day - 1))
						)
					)
			if not row.equipment:
				continue
			for other, other_start, other_end in by_unit.get(unit_key(row.equipment, row.vehicle_number), []):
				if start <= other_end and other_start <= end:
					frappe.throw(
						_(
							"Row {0}: {1} is also on row {2} for {3} to {4}. For a vehicle in more than one cost "
							"center, give each row its own From Date and To Date."
						).format(row.idx, label, other.idx, formatdate(max(start, other_start)), formatdate(min(end, other_end)))
					)
			by_unit.setdefault(unit_key(row.equipment, row.vehicle_number), []).append((row, start, end))

	def calculate_hours(self, units):
		from oerp_custom.overrides.hiring_vehicle import unit_key

		units_by_key = {unit_key(u.get("equipment"), u.get("vehicle_number")): u for u in units}

		total_normal = total_ot = total_bd = 0

		for row in self.get("details") or []:
			# the row's own days only: another row's days of a split vehicle are not breakdown here
			active_day_fields = self.get_row_day_fields(row)
			day_total = sum(flt(row.get(f)) for f in active_day_fields)
			unit = units_by_key.get(unit_key(row.equipment, row.vehicle_number))
			threshold = flt(unit.get("total_operational_hours")) if unit else 0

			if row.status in NOT_BILLABLE_STATUSES:
				row.normal_hours = 0
				row.overtime_hours = 0
				row.breakdown_hours = 0
			elif row.status == "Breakdown":
				row.breakdown_hours = day_total
				row.normal_hours = 0
				row.overtime_hours = 0
			else:
				if threshold:
					normal = overtime = deficit = 0
					for f in active_day_fields:
						value = flt(row.get(f))
						normal += min(value, threshold)
						overtime += max(0, value - threshold)
						deficit += max(0, threshold - value)
					row.normal_hours = normal
					row.overtime_hours = overtime
					# Shortfall below the daily operational hours, for every billing frequency
					# (blank / Daily / Hourly too, not only Monthly).
					row.breakdown_hours = deficit
				else:
					# Without the daily hours OT and Breakdown can't be worked out
					self.throw_missing_operational_hours(row, unit)

			total_normal += row.normal_hours
			total_ot += row.overtime_hours
			total_bd += row.breakdown_hours

		self.total_normal_hours = total_normal
		self.total_overtime_hours = total_ot
		self.total_breakdown_hours = total_bd

	def validate_no_duplicate_period(self):
		"""An equipment already billed for a period shouldn't be timesheeted
		again for a period that overlaps it, against the same contract —
		that would double-count (and potentially double-bill, once it goes
		through a Hiring Receipt) the same days.
		"""
		if not (self.service_from_date and self.service_to_date):
			return
		if not (self.hiring_contract or self.purchase_order):
			return

		from oerp_custom.overrides.hiring_vehicle import unit_key, unit_label

		own_rows = {}
		for row in self.get("details") or []:
			if row.equipment:
				own_rows.setdefault(unit_key(row.equipment, row.vehicle_number), []).append(self.row_period(row))
		equipment_codes = list({row.equipment for row in self.get("details") or [] if row.equipment})
		if not equipment_codes:
			return

		# Hiring Contract-sourced timesheets only conflict with others against the same
		# contract; Purchase Order-sourced ones only conflict with others against the same PO.
		source_field = "hiring_contract" if self.hiring_contract else "purchase_order"
		source_value = self.hiring_contract or self.purchase_order

		# the same unit (equipment + Vehicle Reg. No.); other vehicles of the equipment are fine
		conflicts = frappe.db.sql(
			f"""
			select et.name, et.service_from_date, et.service_to_date, etd.equipment, etd.equipment_name,
				etd.vehicle_number, etd.from_date, etd.to_date
			from `tabEquipment Timesheet` et
			inner join `tabEquipment Timesheet Detail` etd
				on etd.parent = et.name and etd.parenttype = 'Equipment Timesheet'
			where et.{source_field} = %(source_value)s
			  and et.name != %(name)s
			  and et.docstatus < 2
			  and etd.equipment in %(equipment_codes)s
			  and et.service_from_date <= %(service_to_date)s
			  and et.service_to_date >= %(service_from_date)s
			""",
			{
				"source_value": source_value,
				"name": self.name or "",
				"equipment_codes": equipment_codes,
				"service_to_date": self.service_to_date,
				"service_from_date": self.service_from_date,
			},
			as_dict=True,
		)
		def overlaps(c):
			start = max(getdate(c.service_from_date), getdate(c.from_date or c.service_from_date))
			end = min(getdate(c.service_to_date), getdate(c.to_date or c.service_to_date))
			return any(
				start <= own_end and own_start <= end
				for own_start, own_end in own_rows.get(unit_key(c.equipment, c.vehicle_number), [])
			)

		# the same vehicle on the same days: another cost center's days of it are fine
		conflict = next((c for c in conflicts if overlaps(c)), None)
		if conflict:
			frappe.throw(
				_(
					"{0} already has a timesheet ({1}) covering an overlapping period against this "
					"contract — adjust the period or remove this equipment."
				).format(
					frappe.bold(unit_label(conflict.equipment_name, conflict.equipment, conflict.vehicle_number)),
					frappe.bold(conflict.name),
				)
			)

	def validate_rejection_remarks(self):
		"""mandatory_depends_on on the field only enforces this in the
		browser — re-checked here so apply_workflow calls, the API and Data
		Import can't reject without a reason either.
		"""
		if self.workflow_state == "Rejected" and not (self.rejection_remarks or "").strip():
			frappe.throw(
				_("Rejection Remarks is mandatory when rejecting an Equipment Timesheet."),
				frappe.MandatoryError,
			)

	def before_cancel(self):
		"""A Hiring Receipt links to timesheets via its own child table (a
		voucher can span several timesheets), not a single Link field —
		check that table instead, filtered to rows still belonging to a
		submitted voucher.
		"""
		row = frappe.db.get_value(
			"Hiring Receipt Timesheet",
			{"timesheet": self.name, "docstatus": 1},
			"parent",
		)
		if row:
			frappe.throw(
				_("Cannot cancel: Hiring Receipt {0} against this timesheet is already submitted. "
				  "Cancel it first.").format(frappe.bold(row))
			)


# ---------------------------------------------------------------------------
# Monthly timesheet upload
#
# Instead of typing day_1..day_31 into the grid, the site fills a sheet
# (Equipment, Equipment Name, Reg. No., Cost Center, Status, 1..31) and
# uploads it. Rows are matched to the contract's equipment, put into the
# Details table and the form is saved, so calculate_hours() works out the
# Normal / OT / BD split exactly as for hand-entered hours.
# ---------------------------------------------------------------------------

TEMPLATE_COLUMNS = ["Equipment", "Equipment Name", "Reg. No.", "Cost Center", "From Date", "To Date", "Status"]
HEADER_FIELDS = {
	"equipment": "equipment",
	"equipment code": "equipment",
	"item": "equipment",
	"item code": "equipment",
	"equipment name": "equipment_name",
	"reg. no.": "vehicle_number",
	"reg no": "vehicle_number",
	"reg. no": "vehicle_number",
	"registration no": "vehicle_number",
	"vehicle number": "vehicle_number",
	"vehicle no": "vehicle_number",
	"cost center": "cost_center",
	"cost centre": "cost_center",
	"from date": "from_date",
	"to date": "to_date",
	"status": "status",
}


def get_period_days(service_from_date, service_to_date):
	if not (service_from_date and service_to_date):
		return 31
	days = (getdate(service_to_date) - getdate(service_from_date)).days + 1
	return max(1, min(31, days))


@frappe.whitelist()
def download_template(hiring_contract=None, service_from_date=None, service_to_date=None):
	"""Excel sheet to fill: one row per contract equipment, one column per day of the period."""
	from frappe.utils.xlsxutils import make_xlsx

	period_days = get_period_days(service_from_date, service_to_date)
	data = [TEMPLATE_COLUMNS + list(range(1, period_days + 1))]

	if hiring_contract:
		frappe.has_permission("Hiring Contract", "read", hiring_contract, throw=True)
		contract = frappe.get_doc("Hiring Contract", hiring_contract)
		cost_center = contract.get("request_cost_center")
		cost_center = cost_center and frappe.db.get_value("Cost Center", cost_center, "cost_center_name")
		for item in contract.items:
			data.append(
				[item.equipment, item.equipment_name, item.vehicle_number, cost_center or "", None, None, "Working"]
				+ [None] * period_days
			)

	month = getdate(service_from_date).strftime("%b %Y") if service_from_date else ""
	frappe.response["filename"] = f"Equipment Timesheet {hiring_contract or ''} {month}".strip() + ".xlsx"
	frappe.response["filecontent"] = make_xlsx(data, "Timesheet").getvalue()
	frappe.response["type"] = "binary"


@frappe.whitelist()
def read_timesheet_file(file_url, hiring_contract, service_from_date=None, service_to_date=None):
	"""Rows for the Details table from an uploaded .xlsx / .csv sheet.

	Equipment is matched to the contract's items by code, Equipment Name or
	Reg. No. (the name alone is enough unless two contract rows share it),
	and Cost Center by its name. All problems are reported together.
	"""
	frappe.has_permission("Equipment Timesheet", "write", throw=True)

	sheet = read_sheet(file_url)
	header_idx, columns = find_header(sheet)
	period_days = get_period_days(service_from_date, service_to_date)
	statuses = frappe.get_meta("Equipment Timesheet Detail").get_options("status").split("\n")
	contract = frappe.get_doc("Hiring Contract", hiring_contract)
	default_cost_center = contract.get("request_cost_center")

	rows, errors = [], []
	for line_no, values in enumerate(sheet[header_idx + 1 :], start=header_idx + 2):
		values = dict((field, values[i] if i < len(values) else None) for i, field in columns.items())
		if all(cstr_value(v) == "" for v in values.values()):
			continue

		row_errors = []
		item = match_contract_item(contract, values, row_errors)
		cost_center = match_cost_center(cstr_value(values.get("cost_center")), row_errors) or default_cost_center
		entered_status = cstr_value(values.get("status")) or "Working"
		status = next((s for s in statuses if s and s.lower() == entered_status.lower()), None)
		if not status:
			row_errors.append(
				_("Status {0} is not one of {1}").format(
					frappe.bold(entered_status), ", ".join(filter(None, statuses))
				)
			)

		row = {
			"equipment": item and item.equipment,
			"equipment_name": item and item.equipment_name,
			"vehicle_number": (item and item.vehicle_number) or cstr_value(values.get("vehicle_number")),
			"rate": item and item.rate,
			"cost_center": cost_center,
			"status": status,
		}
		# a vehicle in two cost centers: one line per cost center with its own dates
		for field in ("from_date", "to_date"):
			value = values.get(field)
			if cstr_value(value) == "":
				continue
			try:
				row[field] = sheet_date(value)
			except ValueError:
				row_errors.append(_("{0} {1} is not a date").format(_(frappe.unscrub(field)), frappe.bold(value)))
		for day in range(1, 32):
			value = values.get(f"day_{day}")
			if cstr_value(value) == "":
				continue
			try:
				hours = flt(value) if isinstance(value, (int, float)) else float(cstr_value(value))
			except ValueError:
				row_errors.append(_("Day {0}: {1} is not a number").format(day, frappe.bold(value)))
				continue
			if hours < 0 or hours > 24:
				row_errors.append(_("Day {0}: {1} hours is not possible").format(day, hours))
			elif hours and day > period_days:
				row_errors.append(_("Day {0} is outside the service period").format(day))
			else:
				row[f"day_{day}"] = hours

		if row_errors:
			errors.append(_("Row {0}: {1}").format(line_no, "; ".join(row_errors)))
		else:
			rows.append(row)

	if errors:
		frappe.throw("<br>".join(errors), title=_("Please correct the sheet and upload again"))
	if not rows:
		frappe.throw(_("No equipment rows found in the sheet."))
	# the same vehicle on two lines is checked on save: each line needs its own From / To Date
	return rows


def sheet_date(value):
	"""A date cell: a real date, or text as 2026-12-31 or in the system date format (31-12-2026)."""
	if hasattr(value, "day"):
		return getdate(value)
	from datetime import datetime

	from frappe.utils import get_user_date_format

	text = cstr_value(value)
	system_format = (
		get_user_date_format().lower().replace("dd", "%d").replace("mm", "%m").replace("yyyy", "%Y")
	)
	for date_format in ("%Y-%m-%d", system_format, system_format.replace("-", "/"), system_format.replace("/", "-")):
		try:
			return datetime.strptime(text, date_format).date()
		except ValueError:
			continue
	raise ValueError(text)


def cstr_value(value):
	return "" if value is None else str(value).strip()


def read_sheet(file_url):
	file = frappe.get_doc("File", {"file_url": file_url})
	extension = (file.file_name or file_url).rsplit(".", 1)[-1].lower()
	if extension == "xlsx":
		from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

		return read_xlsx_file_from_attached_file(fcontent=file.get_content())
	if extension == "csv":
		from frappe.utils.csvutils import read_csv_content

		return read_csv_content(file.get_content())
	frappe.throw(_("Upload the timesheet as an Excel (.xlsx) or CSV file."))


def find_header(sheet):
	"""Index of the header row and {column index: fieldname}; day columns are 1..31 (or dates)."""
	for idx, values in enumerate(sheet[:10]):
		columns = {}
		for i, value in enumerate(values):
			if hasattr(value, "day") and not isinstance(value, str):  # a date used as the column title
				columns[i] = f"day_{value.day}"
				continue
			label = cstr_value(value).lower()
			if label in HEADER_FIELDS:
				columns[i] = HEADER_FIELDS[label]
			else:
				try:
					day = float(label)
				except ValueError:
					continue
				if day.is_integer() and 1 <= day <= 31:
					columns[i] = f"day_{int(day)}"

		fields = set(columns.values())
		if fields & {"equipment", "equipment_name", "vehicle_number"} and any(f.startswith("day_") for f in fields):
			return idx, columns

	frappe.throw(
		_("Header row not found. The sheet needs the columns {0} and one column per day (1, 2, 3 …).").format(
			", ".join(TEMPLATE_COLUMNS)
		)
	)


def match_contract_item(contract, values, errors):
	code = cstr_value(values.get("equipment")).lower()
	name = cstr_value(values.get("equipment_name")).lower()
	reg_no = cstr_value(values.get("vehicle_number")).lower()
	label = cstr_value(values.get("equipment")) or cstr_value(values.get("equipment_name")) or reg_no

	matches = [
		item
		for item in contract.items
		if (code and code in {(item.equipment or "").lower(), (item.equipment_name or "").lower()})
		or (not code and name and name == (item.equipment_name or "").lower())
		or (not code and not name and reg_no and reg_no == (item.vehicle_number or "").lower())
	]
	if len(matches) > 1 and reg_no:
		matches = [item for item in matches if (item.vehicle_number or "").lower() == reg_no] or matches

	if len(matches) == 1:
		return matches[0]
	if not matches:
		errors.append(_("Equipment {0} is not in contract {1}").format(frappe.bold(label), contract.name))
	else:
		errors.append(_("Equipment {0} is on the contract more than once; enter its Reg. No.").format(frappe.bold(label)))


def match_cost_center(value, errors):
	if not value:
		return
	if frappe.db.exists("Cost Center", {"name": value, "is_group": 0}):
		return value
	cost_center = frappe.db.get_value("Cost Center", {"cost_center_name": value, "is_group": 0})
	if not cost_center:
		errors.append(_("Cost Center {0} not found").format(frappe.bold(value)))
	return cost_center
