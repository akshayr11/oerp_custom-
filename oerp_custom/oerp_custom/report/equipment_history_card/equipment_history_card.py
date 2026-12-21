# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Equipment History Card: certificates, renewals and maintenance of the enabled equipment in the
Equipment Register (hired, owned and fleet), for one equipment or all of them.

A hired unit has one register entry per contract, so the entries of a company with the same
Registration No are one unit here: its history includes what was recorded under an earlier
(now disabled) entry.

- Certificate: Equipment Certificate rows whose validity overlaps the period. Also shown together in
  the Certificate Details section above the table.
- Certificate Renewal: submitted renewals dated in the period (a renewal overwrites the dates on the
  certificate, so this is where the earlier validity is kept).
- Maintenance: Fleet MS Job Cards dated in the period, made for the equipment or for its Fleet Vehicle.

Equipment Register (oerp_projects) and the fleet doctypes (fleet_ms) belong to other apps.
"""

import frappe
from frappe import _
from frappe.utils import cstr, escape_html, flt, formatdate, getdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set From Date and To Date"))
	filters.from_date, filters.to_date = getdate(filters.from_date), getdate(filters.to_date)
	if filters.from_date > filters.to_date:
		frappe.throw(_("From Date cannot be after To Date"))

	units = get_units(filters.equipment)
	add_certificates(units, filters)
	add_renewals(units, filters)
	add_job_cards(units, filters)

	data = []
	for unit in units:
		unit.records.sort(key=lambda r: (r.date or getdate("1900-01-01"), cstr(r.document)))
		for record in unit.records or [frappe._dict(record=_("No records"))]:
			record.update(
				equipment=unit.name,
				equipment_name=unit.equipment_name,
				category=unit.category,
				reg_no=unit.display_reg_no,
			)
			data.append(record)

	return get_columns(), data, get_message(units, filters)


def norm(value):
	return cstr(value).strip().upper()


def get_units(equipment=None):
	"""One entry per physical unit: the enabled register entry, all its register names, assets,
	registration no and Fleet Vehicles."""
	registers = frappe.db.sql(
		"""select name, equipment_name, company, equipment_source, asset, reg_no, vendor_contract,
			valid_from, valid_to, disabled
		from `tabEquipment Register`
		order by disabled, valid_to desc, name""",
		as_dict=True,
	)
	if equipment:
		selected = next((r for r in registers if r.name == equipment), None)
		if not selected:
			frappe.throw(_("Equipment {0} is not in the Equipment Register").format(equipment))
		if selected.disabled:
			frappe.throw(_("Equipment {0} is disabled in the Equipment Register").format(equipment))

	def key(r):
		if r.equipment_source == "Hired" and norm(r.reg_no):
			return (r.company, norm(r.reg_no))
		return r.name

	units = {}
	for r in registers:  # enabled entries first, so a unit is described by its current one
		unit = units.get(key(r))
		if not unit:
			if r.disabled:
				continue
			unit = units[key(r)] = frappe._dict(r, registers=[], records=[], fleet=[])
		unit.registers.append(r.name)
	if equipment:
		unit = units[key(selected)]
		unit.update(selected)
		units = {key(selected): unit}

	assets = {}
	asset_names = [u.asset for u in units.values() if u.asset]
	if asset_names:
		assets = {
			a.name: a
			for a in frappe.get_all(
				"Asset", {"name": ("in", asset_names)}, ["name", "item_code", "custom_vehicle_number"]
			)
		}
	fleet = []
	if frappe.db.table_exists("Fleet Vehicle"):
		fleet = frappe.db.sql(
			"select name, vehicle, license_plate from `tabFleet Vehicle` where docstatus < 2", as_dict=True
		)

	for unit in units.values():
		asset = assets.get(unit.asset) or frappe._dict()
		unit.item_code = asset.item_code
		unit.plate = norm(unit.reg_no or asset.custom_vehicle_number)
		unit.fleet = [
			f
			for f in fleet
			if (unit.asset and f.vehicle == unit.asset)
			or (unit.equipment_source == "Hired" and unit.plate and norm(f.license_plate) == unit.plate)
		]
		unit.category = _("Hired") if unit.equipment_source == "Hired" else _("Fleet") if unit.fleet else _("Equipment")
		unit.display_reg_no = (
			unit.reg_no or asset.custom_vehicle_number or (unit.fleet[0].license_plate if unit.fleet else None)
		)
	return sorted(units.values(), key=lambda u: (cstr(u.equipment_name), u.name))


def match_certificates(units):
	"""{Equipment Certificate: unit}. By its Equipment Register link; certificates from before that
	link by Registration No, else by Item when only one certificate-less owned unit can have it."""
	by_register = {name: unit for unit in units for name in unit.registers}
	matched = {}
	for c in frappe.db.sql(
		"select name, equipment_register, equipment, vehicle_number from `tabEquipment Certificate`", as_dict=True
	):
		if c.equipment_register:
			unit = by_register.get(c.equipment_register)
		elif norm(c.vehicle_number):
			unit = next((u for u in units if u.plate == norm(c.vehicle_number)), None)
		else:
			unit = None
			if c.equipment and frappe.db.count("Asset", {"item_code": c.equipment, "docstatus": 1}) == 1:
				unit = next((u for u in units if u.item_code == c.equipment), None)
		if unit:
			matched[c.name] = unit
	return matched


def add_certificates(units, filters):
	matched = match_certificates(units)
	if not matched:
		return
	for row in frappe.db.sql(
		"""select parent, certificate_type, certificate_number, issue_date, expiry_date, status, remarks
		from `tabEquipment Certificate Detail`
		where parenttype = 'Equipment Certificate' and parent in %(parents)s
			and (issue_date is null or issue_date <= %(to_date)s)
			and (expiry_date is null or expiry_date >= %(from_date)s)""",
		{"parents": tuple(matched), "from_date": filters.from_date, "to_date": filters.to_date},
		as_dict=True,
	):
		matched[row.parent].records.append(
			frappe._dict(
				record=_("Certificate"),
				doc_type="Equipment Certificate",
				document=row.parent,
				date=row.issue_date,
				valid_until=row.expiry_date,
				details=join(row.certificate_type, row.certificate_number),
				certificate_type=row.certificate_type,
				certificate_number=row.certificate_number,
				status=row.status,
				remarks=row.remarks,
			)
		)


def add_renewals(units, filters):
	matched = match_certificates(units)
	if not matched:
		return
	for row in frappe.db.sql(
		"""select r.name, r.renewal_date, r.remarks, ifnull(d.equipment_certificate, r.equipment_certificate) as certificate,
			d.certificate_type, d.certificate_number, d.previous_issue_date, d.previous_expiry_date, d.new_expiry_date
		from `tabEquipment Certificate Renewal` r
		inner join `tabEquipment Certificate Renewal Detail` d
			on d.parent = r.name and d.parenttype = 'Equipment Certificate Renewal'
		where r.docstatus = 1 and r.renewal_date between %(from_date)s and %(to_date)s""",
		{"from_date": filters.from_date, "to_date": filters.to_date},
		as_dict=True,
	):
		unit = matched.get(row.certificate)
		if not unit:
			continue
		previous = None
		if row.previous_expiry_date:
			previous = _("previous validity {0} to {1}").format(
				formatdate(row.previous_issue_date) if row.previous_issue_date else "-",
				formatdate(row.previous_expiry_date),
			)
		unit.records.append(
			frappe._dict(
				record=_("Certificate Renewal"),
				doc_type="Equipment Certificate Renewal",
				document=row.name,
				date=row.renewal_date,
				valid_until=row.new_expiry_date,
				details=join(row.certificate_type, row.certificate_number, previous),
				status=_("Renewed"),
				remarks=row.remarks,
			)
		)


def add_job_cards(units, filters):
	if not frappe.db.table_exists("Fleet MS Job Card"):
		return
	by_register = {name: unit for unit in units for name in unit.registers}
	by_vehicle = {f.name: unit for unit in units for f in unit.fleet}
	# a job card created from a Fleet Notification can have no Posting Date
	cards = frappe.db.sql(
		"""select name, ifnull(posting_date, date(creation)) as date, type_of_maintenance, job_card_status,
			job_allocation, dealer, total_job_card_cost, vehicle, custom_equipment
		from `tabFleet MS Job Card`
		where docstatus < 2 and ifnull(posting_date, date(creation)) between %(from_date)s and %(to_date)s""",
		{"from_date": filters.from_date, "to_date": filters.to_date},
		as_dict=True,
	)
	cards = [(c, by_register.get(c.custom_equipment) or by_vehicle.get(c.vehicle)) for c in cards]
	cards = [(c, unit) for c, unit in cards if unit]
	if not cards:
		return

	# the task column in use has changed over time: custom_tasks now, task_name / task before
	columns = [c for c in ("custom_tasks", "task_name", "task") if frappe.db.has_column("Fleet Task", c)]
	tasks = {}
	for t in frappe.db.sql(
		f"""select parent, {", ".join(columns)} from `tabFleet Task`
		where parenttype = 'Fleet MS Job Card' and parent in %(parents)s order by parent, idx""",
		{"parents": tuple(c.name for c, unit in cards)},
		as_dict=True,
	):
		task = next((t[c] for c in columns if t[c]), None)
		if task:
			tasks.setdefault(t.parent, []).append(task)

	for c, unit in cards:
		unit.records.append(
			frappe._dict(
				record=_("Maintenance"),
				doc_type="Fleet MS Job Card",
				document=c.name,
				date=getdate(c.date),
				details=join(c.type_of_maintenance, ", ".join(tasks.get(c.name, []))),
				status=c.job_card_status,
				done_by=join(c.job_allocation, c.dealer),
				cost=flt(c.total_job_card_cost, 3),
			)
		)


def join(*parts):
	return " - ".join(cstr(p) for p in parts if p)


def get_message(units, filters):
	card = get_card(units[0]) if filters.equipment else ""
	return f"""<div>
		<h4>{_("HISTORY CARD OF EQUIPMENT")}</h4>
		<p>{_("From")}: {formatdate(filters.from_date)} &nbsp;&nbsp; {_("To")}: {formatdate(filters.to_date)}</p>
		{card}
		<h5 style="margin-top: 15px;">{_("Certificate Details")}</h5>
		{get_certificate_table(units, show_equipment=not filters.equipment)}
		<h5 style="margin-top: 15px;">{_("Certificates, Services and Maintenance")}</h5>
	</div>"""


def get_certificate_table(units, show_equipment):
	headers = [_("Certificate Type"), _("Certificate Number"), _("Issue Date"), _("Expiry Date"), _("Status")]
	if show_equipment:
		headers = [_("Equipment"), _("Registration No"), *headers]
	rows = []
	for unit in units:
		for r in unit.records:
			if r.doc_type != "Equipment Certificate":
				continue
			row = [
				r.certificate_type,
				r.certificate_number,
				formatdate(r.date) if r.date else "",
				formatdate(r.valid_until) if r.valid_until else "",
				r.status,
			]
			rows.append([unit.equipment_name, unit.display_reg_no, *row] if show_equipment else row)
	head = "".join(f"<td><b>{h}</b></td>" for h in headers)
	body = "".join(
		"<tr>" + "".join(f"<td>{escape_html(cstr(value))}</td>" for value in row) + "</tr>" for row in rows
	)
	if not rows:
		body = f"<tr><td colspan='{len(headers)}'>{_('No certificates found')}</td></tr>"
	return f'<table class="table table-bordered"><tr>{head}</tr>{body}</table>'


def get_card(unit):
	rows = [
		(_("Equipment"), unit.equipment_name),
		(_("Type"), unit.category),
		(_("Registration No"), unit.display_reg_no),
		(_("Asset"), unit.asset),
		(_("Vendor Contract"), unit.vendor_contract),
	]
	if unit.valid_from or unit.valid_to:
		rows.append((_("Contract Period"), join(formatdate(unit.valid_from), formatdate(unit.valid_to))))
	if unit.fleet:
		meta = frappe.get_meta("Fleet Vehicle")
		fields = [
			f
			for f in ("fleet_id", "make", "model", "chassis_no", "location", "mulkiya_no", "mulkiya_expiry_date")
			if meta.has_field(f)
		]
		vehicle = frappe.db.get_value("Fleet Vehicle", unit.fleet[0].name, fields, as_dict=True) or {}
		for f in fields:
			value = vehicle.get(f)
			rows.append((_(meta.get_label(f)), formatdate(value) if value and f.endswith("_date") else value))
	html = "".join(
		f"<tr><td><b>{label}</b></td><td>{escape_html(cstr(value))}</td></tr>" for label, value in rows if value
	)
	return f'<table class="table table-bordered" style="width: 60%">{html}</table>'


def get_columns():
	return [
		{"label": _("Equipment"), "fieldname": "equipment", "fieldtype": "Link", "options": "Equipment Register", "width": 170},
		{"label": _("Equipment Name"), "fieldname": "equipment_name", "fieldtype": "Data", "width": 230},
		{"label": _("Type"), "fieldname": "category", "fieldtype": "Data", "width": 95},
		{"label": _("Registration No"), "fieldname": "reg_no", "fieldtype": "Data", "width": 120},
		{"label": _("Record"), "fieldname": "record", "fieldtype": "Data", "width": 140},
		{"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 105},
		{"label": _("Details"), "fieldname": "details", "fieldtype": "Data", "width": 320},
		{"label": _("Valid Until"), "fieldname": "valid_until", "fieldtype": "Date", "width": 105},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{"label": _("Done By"), "fieldname": "done_by", "fieldtype": "Data", "width": 150},
		{"label": _("Cost"), "fieldname": "cost", "fieldtype": "Currency", "width": 110},
		{"label": _("Document Type"), "fieldname": "doc_type", "fieldtype": "Data", "width": 170},
		{"label": _("Document No"), "fieldname": "document", "fieldtype": "Dynamic Link", "options": "doc_type", "width": 190},
		{"label": _("Remarks"), "fieldname": "remarks", "fieldtype": "Data", "width": 200},
	]
