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
from frappe.utils import flt


def norm(value):
	return (value or "").strip().upper()


def unit_key(equipment, vehicle_number):
	return (equipment or "", norm(vehicle_number))


def unit_label(equipment_name, equipment, vehicle_number):
	label = equipment_name or equipment or ""
	return f"{label} ({vehicle_number})" if vehicle_number else label


# A blank billing Frequency on a contract item follows its UOM -- otherwise it fell back to
# Daily, and a per-Month rate got multiplied by the days worked (780/month x 28 days = 21,840).
UOM_FREQUENCY = (("month", "Monthly"), ("day", "Daily"), ("hour", "Hourly"), ("hr", "Hourly"), ("year", "Yearly"), ("annum", "Yearly"))


def effective_frequency(frequency, uom):
	"""The contract item's Frequency, else the one its UOM implies (Month -> Monthly, Day -> Daily,
	Hour -> Hourly, Year -> Yearly), else blank (callers keep their own default)."""
	if frequency:
		return frequency
	uom = (uom or "").strip().lower()
	for prefix, value in UOM_FREQUENCY:
		if uom.startswith(prefix):
			return value
	return frequency


def _with_effective_frequency(rows):
	for row in rows:
		row.frequency = effective_frequency(row.get("frequency"), row.get("uom"))
	return rows


def get_contract_units(hiring_contract):
	return _with_effective_frequency(
		frappe.get_all(
			"Hiring Contract Item",
			filters={"parent": hiring_contract, "parenttype": "Hiring Contract"},
			fields=["name", "equipment", "equipment_name", "vehicle_number", "uom", "frequency", "rate", "qty"],
			order_by="idx asc",
		)
	)


def _vehicle_from_description(description, equipment_name):
	"""Reverse of unit_label: "{equipment_name} ({reg_no})" -> reg_no, or None. Only ever
	produced by the old Hiring Contract -> PO path (oerp_custom.overrides.hiring_contract); the
	newer Vendor Contract -> Blanket Order -> PO path carries the reg. no. via PO Item's own
	custom_reg_no field instead (see below) -- this is a fallback for POs that don't have it."""
	description = (description or "").strip()
	prefix = f"{equipment_name or ''} ("
	if description.startswith(prefix) and description.endswith(")"):
		return description[len(prefix):-1].strip() or None
	return None


def get_po_contract_units(purchase_order):
	"""Equivalent of get_contract_units, but resolved per Purchase Order Item row through that
	row's own custom_vendor_contract (already set by
	oerp_custom.overrides.purchase_order.validate_contract_scope on every PO save) instead of a
	single Hiring Contract -- a PO's rows can in principle name different Vendor Contracts, so
	this resolves one unit per row, not per contract.

	The reg. no. for a row comes from its own custom_reg_no (set automatically by core's mapper
	when the PO is made from a Blanket Order, which itself got it from the Vendor Contract's own
	reg_no via oerp_custom.overrides.vendor_contract.make_blanket_order), falling back to
	Description-parsing for POs made the older way (no Blanket Order involved).
	"""
	rows = frappe.get_all(
		"Purchase Order Item",
		filters={"parent": purchase_order},
		fields=[
			"item_code",
			"item_name",
			"description",
			"custom_vendor_contract",
			"custom_reg_no",
			"blanket_order",
			"cost_center",
		],
	)
	po_cost_center = frappe.db.get_value("Purchase Order", purchase_order, "cost_center")

	units = []
	contract_items_cache = {}
	bo_contract_cache = {}
	for row in rows:
		if not row.custom_vendor_contract and row.blanket_order:
			# A PO made from a Blanket Order only gets custom_vendor_contract auto-filled
			# when exactly one live contract covers the item -- the Blanket Order's own
			# Vendor Contract is the real source either way.
			if row.blanket_order not in bo_contract_cache:
				bo_contract_cache[row.blanket_order] = frappe.db.get_value(
					"Blanket Order", row.blanket_order, "custom_vendor_contract"
				)
			row.custom_vendor_contract = bo_contract_cache[row.blanket_order]
		if not row.custom_vendor_contract:
			continue
		if row.custom_vendor_contract not in contract_items_cache:
			contract_items_cache[row.custom_vendor_contract] = _with_effective_frequency(
				[
					frappe._dict(
						{**c, "equipment": c.item, "vehicle_number": c.pop("reg_no"), "vendor_contract_item": c.pop("name")}
					)
					for c in frappe.get_all(
						"Vendor Contract Items Table",
						filters={"parent": row.custom_vendor_contract, "parenttype": "Vendor Contract"},
						fields=["name", "item", "rate", "uom", "frequency", "reg_no", "item_tax_template"],
					)
				]
			)
		candidates = [c for c in contract_items_cache[row.custom_vendor_contract] if c.item == row.item_code]

		vehicle_number = row.custom_reg_no or _vehicle_from_description(row.description, row.item_name)
		unit = find_unit(candidates, row.item_code, vehicle_number, throw=False)
		if not unit and len(candidates) == 1:
			unit = candidates[0]
		if unit:
			units.append(
				frappe._dict(
					{
						**unit,
						"equipment": row.item_code,
						"equipment_name": row.item_name,
						"vendor_contract": row.custom_vendor_contract,
						# the PO row's cost center (else the PO's) -- the Equipment Timesheet row takes it
						"cost_center": row.cost_center or po_cost_center,
					}
				)
			)
	return _with_registers(units)


def _with_registers(units):
	"""Each unit's Equipment Register (HIR-<contract row>) and whether it can go on a timesheet:
	only Mobilized equipment with a Reg No (oerp_custom.overrides.equipment_register)."""
	from oerp_custom.overrides.equipment_register import has_status_field, is_mobilized

	if not units or not has_status_field():
		return units
	for unit in units:
		register = f"HIR-{unit.get('vendor_contract_item')}"
		if not unit.get("vendor_contract_item") or not frappe.db.exists("Equipment Register", register):
			unit.mobilized, unit.not_mobilized_reason = False, _(
				"{0} has no Equipment Register entry; it is created when the Hiring Vendor Contract {1} is Active."
			).format(frappe.bold(unit.get("equipment_name") or unit.get("equipment")), unit.get("vendor_contract") or "")
			continue
		unit.equipment_register = register
		unit.mobilized, unit.not_mobilized_reason = is_mobilized(register)
		if unit.mobilized:
			unit.vehicle_number = frappe.db.get_value("Equipment Register", register, "reg_no")
	return units


def get_po_units_with_thresholds(purchase_order):
	"""get_po_contract_units, each unit also carrying its own Vendor Contract's Total
	Operational Hours -- a PO's rows can in principle resolve to different Vendor Contracts,
	so this is resolved per contract, not once for the whole PO.
	"""
	units = get_po_contract_units(purchase_order)
	thresholds = {}
	for u in units:
		vc = u["vendor_contract"]
		if vc not in thresholds:
			thresholds[vc] = flt(frappe.db.get_value("Vendor Contract", vc, "total_operational_hours"))
		u["total_operational_hours"] = thresholds[vc]
	return units


def validate_single_source(doc):
	"""Equipment Timesheet / Hiring Receipt validate: exactly one of Hiring Contract or
	Purchase Order -- both flows are allowed (Fleet Hiring Request -> Hiring Contract, and the
	newer MR -> Vendor Contract -> Blanket Order -> PO), but a document can't be sourced from
	both at once.
	"""
	if bool(doc.get("hiring_contract")) == bool(doc.get("purchase_order")):
		frappe.throw(_("Set exactly one of Contract or Purchase Order, not both or neither."))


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
