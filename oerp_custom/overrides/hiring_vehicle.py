"""Equipment and Vehicle Reg. No. together identify a hired unit through the hiring process
(Hiring Contract -> Equipment Timesheet -> Hiring Receipt -> Purchase Order / Receipt lines): the
same equipment (e.g. "Hiring of Water Tanker") can be hired with several vehicles, each with its
own rate, frequency, hours and bill.

- Hiring Contract: an equipment + reg. no. once; an equipment on more than one row needs the
  Reg. No. on each row.
- Equipment Timesheet: each row is a contract unit (reg. no. filled in from the contract when
  the equipment is on it once); a unit once per timesheet and not on two overlapping timesheets.
- Hiring Receipt: rows are by timesheet + equipment + reg. no.; rate / frequency from that unit.
"""

import frappe
from frappe import _


def norm(value):
	return (value or "").strip().upper()


def unit_key(equipment, vehicle_number):
	return (equipment or "", norm(vehicle_number))


def unit_label(equipment_name, equipment, vehicle_number):
	label = equipment_name or equipment or ""
	return f"{label} ({vehicle_number})" if vehicle_number else label


def get_contract_units(hiring_contract):
	return frappe.get_all(
		"Hiring Contract Item",
		filters={"parent": hiring_contract, "parenttype": "Hiring Contract"},
		fields=["name", "equipment", "equipment_name", "vehicle_number", "uom", "frequency", "rate", "qty"],
		order_by="idx asc",
	)


def find_unit(units, equipment, vehicle_number, hiring_contract=None, throw=True):
	"""The contract unit of the equipment + reg. no.; without a reg. no. the equipment's only unit."""
	rows = [u for u in units if u.equipment == equipment]
	if vehicle_number:
		rows = [u for u in rows if norm(u.vehicle_number) == norm(vehicle_number)]
	if len(rows) == 1:
		return rows[0]
	if not throw:
		return None
	label = unit_label(None, equipment, vehicle_number)
	if not rows:
		frappe.throw(_("{0} is not on Hiring Contract {1}.").format(frappe.bold(label), hiring_contract or ""))
	frappe.throw(
		_("{0} is on Hiring Contract {1} with more than one vehicle ({2}): enter the Vehicle Reg. No.").format(
			frappe.bold(label), hiring_contract or "", ", ".join(u.vehicle_number or "-" for u in rows)
		)
	)


def find_timesheet_unit(details, equipment, vehicle_number, timesheet=None, throw=True):
	"""The Equipment Timesheet Detail row of the equipment + reg. no.; without a reg. no. the
	equipment's only row. Mirrors find_unit, but against a timesheet's own rows rather than a
	contract's.
	"""
	rows = [r for r in details if r.equipment == equipment]
	if vehicle_number:
		rows = [r for r in rows if norm(r.vehicle_number) == norm(vehicle_number)]
	if len(rows) == 1:
		return rows[0]
	if not throw:
		return None
	label = unit_label(None, equipment, vehicle_number)
	if not rows:
		frappe.throw(_("{0} does not appear on timesheet {1}.").format(frappe.bold(label), timesheet or ""))
	frappe.throw(
		_("{0} is on timesheet {1} with more than one vehicle ({2}): enter the Vehicle Reg. No.").format(
			frappe.bold(label), timesheet or "", ", ".join(r.vehicle_number or "-" for r in rows)
		)
	)


def validate_contract_units(doc, method=None):
	"""Hiring Contract validate."""
	count = {}
	for row in doc.get("items") or []:
		count[row.equipment] = count.get(row.equipment, 0) + 1
	seen = {}
	for row in doc.get("items") or []:
		if row.vehicle_number:
			row.vehicle_number = row.vehicle_number.strip()
		if count.get(row.equipment, 0) > 1 and not row.vehicle_number:
			frappe.throw(
				_("Row {0}: {1} is on the contract more than once; enter the Vehicle Reg. No. of each row.").format(
					row.idx, frappe.bold(row.equipment_name or row.equipment)
				)
			)
		key = unit_key(row.equipment, row.vehicle_number)
		if key in seen:
			frappe.throw(
				_("Row {0}: {1} is already on row {2}.").format(
					row.idx, frappe.bold(unit_label(row.equipment_name, row.equipment, row.vehicle_number)), seen[key]
				)
			)
		seen[key] = row.idx


def fill_vehicle_numbers(apply=0):
	"""One-off: Vehicle Reg. No. on Equipment Timesheet / Hiring Receipt rows made before it was
	carried through, from the contract where the equipment is on it once. Dry run by default:
	    bench --site <site> execute oerp_custom.overrides.hiring_vehicle.fill_vehicle_numbers
	    ... --kwargs "{'apply': 1}"
	"""
	apply = frappe.utils.cint(apply)
	changes = 0
	units_by_contract = {}

	def units(contract):
		if contract not in units_by_contract:
			units_by_contract[contract] = get_contract_units(contract)
		return units_by_contract[contract]

	for row in frappe.db.sql(
		"""select d.name, d.parent, d.equipment, t.hiring_contract
		from `tabEquipment Timesheet Detail` d join `tabEquipment Timesheet` t on t.name = d.parent
		where d.parenttype = 'Equipment Timesheet' and ifnull(d.vehicle_number, '') = ''""",
		as_dict=True,
	):
		unit = find_unit(units(row.hiring_contract), row.equipment, None, throw=False)
		if unit and unit.vehicle_number:
			changes += 1
			print(f"Timesheet {row.parent}: {row.equipment} -> {unit.vehicle_number}")
			if apply:
				frappe.db.set_value("Equipment Timesheet Detail", row.name, "vehicle_number", unit.vehicle_number, update_modified=False)

	if frappe.get_meta("Hiring Receipt Timesheet").has_field("vehicle_number"):
		for row in frappe.db.sql(
			"""select r.name, r.parent, r.equipment, r.timesheet, h.hiring_contract
			from `tabHiring Receipt Timesheet` r join `tabHiring Receipt` h on h.name = r.parent
			where r.parenttype = 'Hiring Receipt' and ifnull(r.vehicle_number, '') = ''""",
			as_dict=True,
		):
			vehicles = frappe.get_all(
				"Equipment Timesheet Detail",
				filters={"parent": row.timesheet, "parenttype": "Equipment Timesheet", "equipment": row.equipment},
				pluck="vehicle_number",
			)
			vehicle = vehicles[0] if len(vehicles) == 1 else None
			if not vehicle:
				unit = find_unit(units(row.hiring_contract), row.equipment, None, throw=False)
				vehicle = unit and unit.vehicle_number
			if vehicle:
				changes += 1
				print(f"Hiring Receipt {row.parent}: {row.equipment} -> {vehicle}")
				if apply:
					frappe.db.set_value("Hiring Receipt Timesheet", row.name, "vehicle_number", vehicle, update_modified=False)

	if apply:
		frappe.db.commit()
		print(f"{changes} row(s) updated")
	else:
		print(f"{changes} row(s) would be updated. Dry run: nothing changed; run with apply 1.")
