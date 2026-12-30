"""Asset Movement: owned assets (core `assets` table) and hired equipment (`custom_hired_items`).

Hired equipment is never an Asset, so it can't go in the core table (Asset Movement Item.asset is
a mandatory Link to Asset). Hired rows come from the Equipment Register instead: every register
with Equipment Source = Hired whose Vendor Contract is valid on the movement date (submitted,
Active, start <= date <= end) and Status = Mobilized. Each row carries its register, contract, equipment (the contract
item), Reg. No. and Project (the contract's WBS by default, editable). Both tables have a Project
column.

Submitting the movement moves the register to the row's target location / new custodian (the only
way to change them once it's mobilized); cancelling moves it back
(oerp_custom.overrides.equipment_register.apply_asset_movement).
"""

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from oerp_custom.overrides.equipment_register import MOBILIZED, apply_asset_movement, has_status_field

INVALID_CONTRACT_STATUSES = ("Superseded", "Terminated", "Cancelled", "Expired", "Closed")


def _valid_contracts(date, company=None):
	"""Hiring Vendor Contracts valid on date: name -> contract."""
	date = getdate(date or nowdate())
	filters = {
		"docstatus": 1,
		"contract_start_date": ("<=", date),
	}
	fields = ["name", "company", "wbs", "contract_start_date", "contract_end_date"]
	has_status = frappe.get_meta("Vendor Contract").has_field("custom_contract_status")
	if has_status:
		fields.append("custom_contract_status")
	contracts = {}
	for c in frappe.get_all("Vendor Contract", filters=filters, fields=fields):
		if c.contract_end_date and getdate(c.contract_end_date) < date:
			continue
		if company and c.company and c.company != company:
			continue  # another company's contract (one without a company is kept)
		if has_status and c.custom_contract_status in INVALID_CONTRACT_STATUSES:
			continue
		contracts[c.name] = c
	return contracts


def _register_filters(contracts):
	"""Hired, enabled, mobilized equipment on one of the contracts."""
	filters = {"equipment_source": "Hired", "disabled": 0, "vendor_contract": ("in", list(contracts))}
	if has_status_field():
		filters["custom_equipment_status"] = MOBILIZED
	return filters


def _hired_registers(date, company=None, names=None):
	"""Equipment Register rows (Hired, enabled) on a contract valid on date, as movement rows."""
	contracts = _valid_contracts(date, company)
	if not contracts:
		return []
	filters = _register_filters(contracts)
	if names:
		filters["name"] = ("in", list(names))
	registers = frappe.get_all(
		"Equipment Register",
		filters=filters,
		fields=["name", "equipment_name", "reg_no", "vendor_contract", "vendor_contract_item"]
		+ (["custom_location", "custom_custodian"] if has_status_field() else []),
		order_by="equipment_name asc, name asc",
	)
	items = {
		r.name: r
		for r in frappe.get_all(
			"Vendor Contract Items Table",
			filters={"name": ("in", [r.vendor_contract_item for r in registers if r.vendor_contract_item] or [""])},
			fields=["name", "item", "item_name", "reg_no"],
		)
	}
	rows = []
	for r in registers:
		item = items.get(r.vendor_contract_item) or frappe._dict()
		contract = contracts[r.vendor_contract]
		rows.append(
			frappe._dict(
				equipment_register=r.name,
				equipment=item.item,
				equipment_name=r.equipment_name or item.item_name,
				vehicle_number=r.reg_no or item.reg_no,
				vendor_contract=r.vendor_contract,
				project=contract.wbs,
				company=contract.company,
				source_location=r.get("custom_location"),
				from_employee=r.get("custom_custodian"),
			)
		)
	return rows


@frappe.whitelist()
def get_hired_equipment(transaction_date=None, company=None):
	"""Backs "Fetch Hired Assets": every hired register valid on the movement date."""
	frappe.has_permission("Asset Movement", "write", throw=True)
	return _hired_registers(transaction_date, company)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def hired_register_query(doctype, txt, searchfield, start, page_len, filters):
	"""Equipment Register picker of a hired row: only hired equipment on a valid contract."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	contracts = _valid_contracts(filters.get("transaction_date"), filters.get("company"))
	if not contracts:
		return []
	return frappe.get_all(
		"Equipment Register",
		filters=_register_filters(contracts),
		or_filters=[["name", "like", f"%{txt}%"], ["equipment_name", "like", f"%{txt}%"], ["reg_no", "like", f"%{txt}%"]],
		fields=["name", "equipment_name", "reg_no"],
		order_by="equipment_name asc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)


@frappe.whitelist()
def get_hired_register_details(equipment_register, transaction_date=None, company=None):
	"""One hired row's details (equipment, name, Reg. No., contract, project); throws if the
	register isn't hired equipment on a contract valid on the movement date."""
	rows = _hired_registers(transaction_date, company, names=[equipment_register])
	if not rows:
		frappe.throw(_not_valid_message(equipment_register, transaction_date))
	return rows[0]


def _not_valid_message(register, date):
	return _("{0} is not mobilized hired equipment on a Vendor Contract valid on {1}.").format(
		frappe.bold(register), frappe.format(getdate(date or nowdate()), {"fieldtype": "Date"})
	)


def validate_hired_asset_contract(doc, method=None):
	"""At least one row in the table that applies; every hired row is a Hired Equipment Register
	on a Vendor Contract valid on the movement date (the picker only shapes what's offered)."""
	if not doc.get("custom_is_hired_asset"):
		if not doc.get("assets"):
			frappe.throw(_("Please add at least one Asset."))
		return

	if not doc.get("custom_hired_items"):
		frappe.throw(_("Please add at least one row to the Hired Assets table."))

	registers = [r.equipment_register for r in doc.custom_hired_items if r.get("equipment_register")]
	valid = {r.equipment_register: r for r in _hired_registers(doc.transaction_date, doc.company, names=registers)} if registers else {}
	seen = set()
	for row in doc.custom_hired_items:
		if not row.get("equipment_register"):
			frappe.throw(_("Row #{0}: select the Equipment Register.").format(row.idx))
		if row.equipment_register in seen:
			frappe.throw(_("Row #{0}: {1} is in the table twice.").format(row.idx, frappe.bold(row.equipment_register)))
		seen.add(row.equipment_register)
		details = valid.get(row.equipment_register)
		if not details:
			frappe.throw(_("Row #{0}: {1}").format(row.idx, _not_valid_message(row.equipment_register, doc.transaction_date)))
		# what the register / contract says; Project stays as chosen
		for field in ("equipment", "equipment_name", "vehicle_number", "vendor_contract", "company"):
			if details.get(field):
				row.set(field, details[field])
		if not row.get("project"):
			row.project = details.project
		# moved from where it is now, from its current custodian
		for field in ("source_location", "from_employee"):
			if details.get(field):
				row.set(field, details[field])
		if not row.get("target_location") and not row.get("to_employee"):
			frappe.throw(_("Row #{0}: enter the Target Location or the To Employee.").format(row.idx))


def on_submit(doc, method=None):
	apply_asset_movement(doc)


def on_cancel(doc, method=None):
	apply_asset_movement(doc, cancel=True)
