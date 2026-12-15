# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Crew Formation: a crew's employees and fleet.

Employees: active Employees and active Hired Employees (hr_custom, CON-EMP-...). A person can be
an active member of one Active crew at a time; untick Is Active on the row (or set the crew
Inactive) to free them for another crew.

Fleet: Equipment Type is an Asset Sub Category (the asset's own units) or Vehicle/Equipment
Hiring (hired units). Equipment Number is then a submitted Asset of that sub category, or the
Reg. No. of a vehicle on an active hiring contract: a submitted Hiring Contract (Contract
Extensions move its end date) or a submitted Vendor Contract of service type Hiring, that has not
ended. Assets are listed as "asset no.: asset name", hired vehicles as "reg. no.: item name". A
unit can be active in one Active crew at a time, like an employee.

Hired Employee and Asset Sub Category are site doctypes (not in every install), so both are used
only when they exist.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, get_link_to_form, getdate, today

HIRING_TYPE = "Vehicle/Equipment Hiring"
HIRED_EMPLOYEE = "Hired Employee"
ASSET_SUB_CATEGORY = "Asset Sub Category"
ACTIVE = "Active"
# assets that are no longer in use
GONE_ASSET_STATUSES = ("Scrapped", "Sold", "Cancelled")


def doctype_exists(doctype):
	return bool(frappe.db.exists("DocType", doctype))


def member_types():
	return ["Employee"] + ([HIRED_EMPLOYEE] if doctype_exists(HIRED_EMPLOYEE) else [])


class CrewFormation(Document):
	def validate(self):
		self.validate_header()
		self.validate_employees()
		self.validate_fleet()

	def is_active_crew(self):
		return self.status == ACTIVE

	def validate_header(self):
		if not self.is_new() and self.has_value_changed("cost_center"):
			from oerp_custom.oerp_custom.doctype.crew_transfer.crew_transfer import get_in_progress_transfer

			transfer = get_in_progress_transfer(self.name)
			if transfer:
				frappe.throw(
					_("The crew is on Crew Transfer {0} till {1}: its cost center cannot be changed now.").format(
						get_link_to_form("Crew Transfer", transfer.name), frappe.format(transfer.to_date, "Date")
					)
				)
		if self.cost_center:
			cc_company = frappe.db.get_value("Cost Center", self.cost_center, "company")
			if cc_company and cc_company != self.company:
				frappe.throw(
					_("Cost Center {0} belongs to {1}, not {2}.").format(
						frappe.bold(self.cost_center), cc_company, self.company
					)
				)
		if self.supervisor and self.is_active_crew():
			status = frappe.db.get_value("Employee", self.supervisor, "status")
			if status != ACTIVE:
				frappe.throw(_("Supervisor {0} is not an active employee.").format(frappe.bold(self.supervisor)))

	def validate_employees(self):
		busy = get_busy_members(self.name) if self.is_active_crew() else {}
		seen = set()
		for row in self.employees:
			if row.employee_type not in member_types():
				frappe.throw(_("Row {0}: Employee Type {1} is not available.").format(row.idx, row.employee_type))
			details = get_member(row.employee_type, row.employee)
			if not details:
				frappe.throw(_("Row {0}: {1} {2} not found.").format(row.idx, row.employee_type, row.employee))
			row.employee_name = details.employee_name
			row.designation = details.designation
			row.department = details.department

			key = (row.employee_type, row.employee)
			if key in seen:
				frappe.throw(_("Row {0}: {1} is in the crew more than once.").format(row.idx, frappe.bold(row.employee_name or row.employee)))
			seen.add(key)

			if not cint(row.is_active) or not self.is_active_crew():
				continue
			if details.status != ACTIVE:
				frappe.throw(
					_("Row {0}: {1} {2} is not active (status {3}). Only active employees can be in a crew.").format(
						row.idx, row.employee_type, frappe.bold(row.employee_name or row.employee), details.status
					)
				)
			if details.company and details.company != self.company:
				frappe.throw(
					_("Row {0}: {1} belongs to {2}, not {3}.").format(
						row.idx, frappe.bold(row.employee_name or row.employee), details.company, self.company
					)
				)
			if key in busy:
				frappe.throw(
					_("Row {0}: {1} is already in crew {2}. Untick Is Active there first.").format(
						row.idx, frappe.bold(row.employee_name or row.employee), crew_link(busy[key])
					),
					title=_("Already in a Crew"),
				)

	def validate_fleet(self):
		busy = get_busy_units(self.name) if self.is_active_crew() else {}
		types = set(get_equipment_type_names())
		seen = set()
		for row in self.fleet:
			if row.equipment_type not in types:
				frappe.throw(
					_("Row {0}: Equipment Type {1} is not an Asset Sub Category or {2}.").format(
						row.idx, frappe.bold(row.equipment_type), HIRING_TYPE
					)
				)
			unit = get_unit(row.equipment_type, row.equipment_number, self.company)
			if not unit:
				frappe.throw(
					_("Row {0}: {1} is not {2}.").format(
						row.idx,
						frappe.bold(row.equipment_number),
						_("a vehicle on an active hiring contract of {0}").format(self.company)
						if row.equipment_type == HIRING_TYPE
						else _("a submitted {0} asset of {1}").format(row.equipment_type, self.company),
					)
				)
			row.equipment_number = unit.value  # as on the contract / asset (e.g. "ab 1234" -> "AB 1234")
			row.equipment_name = unit.label
			row.contract_type = unit.get("contract_type")
			row.contract = unit.get("contract")

			key = unit_key(row.equipment_type, row.equipment_number)
			if key in seen:
				frappe.throw(_("Row {0}: {1} is in the fleet more than once.").format(row.idx, frappe.bold(row.equipment_number)))
			seen.add(key)

			if row.status != ACTIVE or not self.is_active_crew():
				continue
			if row.operator and frappe.db.get_value("Employee", row.operator, "status") != ACTIVE:
				frappe.throw(_("Row {0}: Operator {1} is not an active employee.").format(row.idx, frappe.bold(row.operator)))
			if key in busy:
				frappe.throw(
					_("Row {0}: {1} is already in crew {2}. Set it Inactive there first.").format(
						row.idx, frappe.bold(row.equipment_number), crew_link(busy[key])
					),
					title=_("Already in a Crew"),
				)


def crew_link(name):
	return get_link_to_form("Crew Formation", name, frappe.db.get_value("Crew Formation", name, "crew_name"))


def unit_key(equipment_type, equipment_number):
	if equipment_type == HIRING_TYPE:
		return (HIRING_TYPE, cstr(equipment_number).strip().upper())
	return ("Asset", cstr(equipment_number).strip())


# ---------------------------------------------------------------- employees


def get_member(employee_type, employee):
	if not employee or employee_type not in member_types():
		return None
	meta = frappe.get_meta(employee_type)
	fields = ["name", "employee_name", "status"] + [f for f in ("designation", "department", "company") if meta.has_field(f)]
	return frappe.db.get_value(employee_type, employee, fields, as_dict=True)


def get_busy_members(exclude_crew=None):
	"""{(employee_type, employee): crew} of the active rows of the other Active crews."""
	rows = frappe.db.sql(
		"""select e.employee_type, e.employee, c.name
		from `tabCrew Formation Employee` e
		join `tabCrew Formation` c on c.name = e.parent and e.parenttype = 'Crew Formation'
		where c.status = %s and e.is_active = 1 and c.name != %s""",
		(ACTIVE, exclude_crew or ""),
	)
	return {(t, e): c for t, e, c in rows}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def crew_employee_query(doctype, txt, searchfield, start, page_len, filters):
	"""Employee / Hired Employee list of a crew row: active, of the crew's company, in no other
	Active crew."""
	if doctype not in member_types():
		return []
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	busy = [e for (t, e) in get_busy_members(filters.get("crew")) if t == doctype]
	meta = frappe.get_meta(doctype)

	conditions = [["status", "=", ACTIVE]]
	if filters.get("company") and meta.has_field("company"):
		conditions.append(["company", "=", filters.get("company")])
	if busy:
		conditions.append(["name", "not in", busy])
	fields = ["name", "employee_name"] + (["designation"] if meta.has_field("designation") else [])
	return frappe.get_all(
		doctype,
		filters=conditions,
		or_filters=[["name", "like", f"%{txt}%"], ["employee_name", "like", f"%{txt}%"]] if txt else None,
		fields=fields,
		start=start,
		page_length=page_len,
		order_by="employee_name asc",
		as_list=True,
	)


@frappe.whitelist()
def get_member_details(employee_type, employee):
	frappe.has_permission("Crew Formation", "read", throw=True)
	details = get_member(employee_type, employee) or {}
	return {k: details.get(k) for k in ("employee_name", "designation", "department")}


# ---------------------------------------------------------------- fleet


def get_equipment_type_names():
	names = []
	if doctype_exists(ASSET_SUB_CATEGORY):
		names = frappe.get_all(ASSET_SUB_CATEGORY, pluck="name", order_by="name asc")
	return names + [HIRING_TYPE]


def asset_has_sub_category():
	return frappe.get_meta("Asset").has_field("asset_sub_category")


def get_assets(equipment_type, company, txt=None, name=None):
	if not asset_has_sub_category():
		return []
	filters = {"docstatus": 1, "asset_sub_category": equipment_type, "status": ("not in", GONE_ASSET_STATUSES)}
	if company:
		filters["company"] = company
	if name:
		filters["name"] = name
	return frappe.get_all(
		"Asset",
		filters=filters,
		or_filters=[["name", "like", f"%{txt}%"], ["asset_name", "like", f"%{txt}%"]] if txt else None,
		fields=["name as value", "asset_name as label"],
		order_by="name asc",
	)



def get_hired_units(company, txt=None):
	"""Vehicles (Reg. No.) on active hiring contracts: submitted Hiring Contracts and submitted
	Hiring Vendor Contracts whose end date has not passed (a vehicle on two: the one that runs
	longest). A Hiring Contract has no company: its request cost center's company is used."""
	values = {"today": getdate(today()), "company": company or "", "txt": f"%{txt or ''}%"}
	rows = frappe.db.sql(
		"""select i.vehicle_number as reg_no, i.equipment as item, i.equipment_name as item_name,
			'Hiring Contract' as contract_type, hc.name as contract, hc.vendor_name, hc.contract_end_date
		from `tabHiring Contract Item` i
		join `tabHiring Contract` hc on hc.name = i.parent and i.parenttype = 'Hiring Contract'
		left join `tabCost Center` cc on cc.name = hc.request_cost_center
		where hc.docstatus = 1
			and ifnull(i.vehicle_number, '') != ''
			and (hc.contract_end_date is null or hc.contract_end_date >= %(today)s)
			and (%(company)s = '' or cc.company is null or cc.company = %(company)s)
			and (i.vehicle_number like %(txt)s or i.equipment_name like %(txt)s or hc.vendor_name like %(txt)s)
		union all
		select i.reg_no, i.item, i.item_name,
			'Vendor Contract', vc.name, vc.vendor_name, vc.contract_end_date
		from `tabVendor Contract Items Table` i
		join `tabVendor Contract` vc on vc.name = i.parent and i.parenttype = 'Vendor Contract'
		where vc.docstatus = 1 and vc.service_type = 'Hiring'
			and ifnull(i.reg_no, '') != ''
			and (vc.contract_end_date is null or vc.contract_end_date >= %(today)s)
			and (%(company)s = '' or vc.company = %(company)s)
			and (i.reg_no like %(txt)s or i.item_name like %(txt)s or vc.vendor_name like %(txt)s)
		order by contract_end_date is null desc, contract_end_date desc""",
		values,
		as_dict=True,
	)
	units, seen = [], set()
	for r in rows:
		key = r.reg_no.strip().upper()
		if key in seen:
			continue
		seen.add(key)
		units.append(
			frappe._dict(
				value=r.reg_no.strip(),
				label=r.item_name or r.item,
				contract_type=r.contract_type,
				contract=r.contract,
				description=_("{0}, {1}, till {2}").format(
					r.vendor_name or "",
					r.contract,
					frappe.format(r.contract_end_date, "Date") if r.contract_end_date else "-",
				),
			)
		)
	return units


def get_unit(equipment_type, equipment_number, company):
	if not equipment_number:
		return None
	if equipment_type == HIRING_TYPE:
		key = cstr(equipment_number).strip().upper()
		return next((u for u in get_hired_units(company) if u.value.upper() == key), None)
	assets = get_assets(equipment_type, company, name=equipment_number)
	return assets[0] if assets else None


def get_busy_units(exclude_crew=None):
	"""{unit key: crew} of the active fleet rows of the other Active crews."""
	rows = frappe.db.sql(
		"""select f.equipment_type, f.equipment_number, c.name
		from `tabCrew Formation Fleet` f
		join `tabCrew Formation` c on c.name = f.parent and f.parenttype = 'Crew Formation'
		where c.status = %s and f.status = %s and c.name != %s""",
		(ACTIVE, ACTIVE, exclude_crew or ""),
	)
	return {unit_key(t, n): c for t, n, c in rows}


@frappe.whitelist()
def get_equipment_types(txt=None):
	frappe.has_permission("Crew Formation", "read", throw=True)
	txt = (txt or "").lower()
	return [{"value": n, "label": n} for n in get_equipment_type_names() if txt in n.lower()]


@frappe.whitelist()
def get_equipment_numbers(txt=None, equipment_type=None, company=None, crew=None):
	"""Units of the type in no other Active crew: assets of the sub category, or hired vehicles."""
	frappe.has_permission("Crew Formation", "read", throw=True)
	if not equipment_type:
		return []
	units = get_hired_units(company, txt) if equipment_type == HIRING_TYPE else get_assets(equipment_type, company, txt)
	busy = get_busy_units(crew)
	return [
		{
			"value": u.value,
			"label": f"{u.value}: {u.label}" if u.label else u.value,
			"description": u.get("description") or "",
		}
		for u in units
		if unit_key(equipment_type, u.value) not in busy
	][:50]


@frappe.whitelist()
def get_equipment_details(equipment_type=None, equipment_number=None, company=None):
	frappe.has_permission("Crew Formation", "read", throw=True)
	unit = get_unit(equipment_type, equipment_number, company) or {}
	return {
		"equipment_name": unit.get("label"),
		"contract_type": unit.get("contract_type"),
		"contract": unit.get("contract"),
	}
