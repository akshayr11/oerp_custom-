# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Fleet History Card.

"Fleet No" filters on Fleet Vehicle's own license_plate (the vehicle's
registration plate) -- not Fleet Vehicle.fleet_id or the linked Asset's
own custom_vehicle_number, which are separate identifiers on this data
model. Fleet Vehicle.vehicle links to an Asset record; that Asset's own
item_code is what Equipment Certificate.equipment is matched against for
the certificate-details section (Equipment Certificate is one record per
equipment Item/type, not per individual vehicle -- see
oerp_custom.overrides.equipment_certificate).

Service/maintenance history comes from Fleet MS Job Card (module Fleet Ms,
a separate app only installed on production) -- this report queries its
tables directly via raw SQL rather than the ORM, so it has no import-time
dependency on fleet_ms being installed, but it also means it was NOT
testable against real data in this app's own local dev environment.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date or not filters.fleet_no:
		frappe.throw(_("Please set From Date, To Date and Fleet No"))

	fleet_vehicle = frappe.db.get_value(
		"Fleet Vehicle", {"license_plate": filters.fleet_no}, "name"
	)
	if not fleet_vehicle:
		frappe.throw(_("No Fleet Vehicle found with License Plate {0}").format(filters.fleet_no))

	columns = get_columns()
	data = get_data(filters, fleet_vehicle)
	message = get_message(filters, fleet_vehicle)
	return columns, data, message


def get_data(filters, fleet_vehicle):
	job_cards = frappe.db.sql(
		"""
		select
			name, posting_date, type_of_maintenance, job_card_status,
			job_allocation, dealer, total_job_card_cost
		from `tabFleet MS Job Card`
		where vehicle = %(fleet_vehicle)s
			and posting_date between %(from_date)s and %(to_date)s
			and docstatus < 2
		order by posting_date, name
		""",
		{"fleet_vehicle": fleet_vehicle, "from_date": filters.from_date, "to_date": filters.to_date},
		as_dict=True,
	)

	if not job_cards:
		return []

	job_card_names = [jc.name for jc in job_cards]
	tasks = frappe.db.sql(
		"""
		select parent, task_name
		from `tabFleet Task`
		where parent in %(names)s
		order by parent, idx
		""",
		{"names": tuple(job_card_names)},
		as_dict=True,
	)
	tasks_by_card = {}
	for t in tasks:
		if t.task_name:
			tasks_by_card.setdefault(t.parent, []).append(t.task_name)

	data = []
	for jc in job_cards:
		jc.tasks_done = ", ".join(tasks_by_card.get(jc.name, [])) or _("NA")
		jc.total_job_card_cost = flt(jc.total_job_card_cost, 3)
		data.append(jc)

	return data


def get_message(filters, fleet_vehicle):
	vehicle = frappe.db.get_value(
		"Fleet Vehicle",
		fleet_vehicle,
		["license_plate", "fleet_id", "make", "model", "chassis_no", "location",
			"mulkiya_no", "mulkiya_expiry_date", "vehicle"],
		as_dict=True,
	)

	asset_row = None
	if vehicle.vehicle:
		asset_row = frappe.db.get_value(
			"Asset", vehicle.vehicle, ["item_code", "custom_vehicle_number"], as_dict=True
		)

	fleet_rows = "".join(
		f"<tr><td><b>{_(label)}</b></td><td>{value or ''}</td></tr>"
		for label, value in [
			("Fleet No", vehicle.license_plate),
			("Fleet ID", vehicle.fleet_id),
			("Make", vehicle.make),
			("Model", vehicle.model),
			("Chassis No", vehicle.chassis_no),
			("Location", vehicle.location),
			("Mulkiya No", vehicle.mulkiya_no),
			("Mulkiya Expiry Date", frappe.format(vehicle.mulkiya_expiry_date, "Date") if vehicle.mulkiya_expiry_date else ""),
			("Vehicle Number", asset_row.custom_vehicle_number if asset_row else ""),
		]
	)

	cert_rows_html = f"<tr><td colspan='5'>{_('No certificates found')}</td></tr>"
	if asset_row and asset_row.item_code:
		cert_rows = frappe.db.sql(
			"""
			select d.certificate_type, d.certificate_number, d.issue_date, d.expiry_date, d.status
			from `tabEquipment Certificate Detail` d
			inner join `tabEquipment Certificate` c on c.name = d.parent
			where c.equipment = %(item_code)s
			order by d.expiry_date
			""",
			{"item_code": asset_row.item_code},
			as_dict=True,
		)
		if cert_rows:
			cert_rows_html = "".join(
				"<tr>"
				f"<td>{c.certificate_type or ''}</td>"
				f"<td>{c.certificate_number or ''}</td>"
				f"<td>{frappe.format(c.issue_date, 'Date') if c.issue_date else ''}</td>"
				f"<td>{frappe.format(c.expiry_date, 'Date') if c.expiry_date else ''}</td>"
				f"<td>{c.status or ''}</td>"
				"</tr>"
				for c in cert_rows
			)

	return f"""
		<div>
			<h4>{_('HISTORY CARD OF FLEET')}</h4>
			<p>{_('From')}: {frappe.format(getdate(filters.from_date), 'Date')}
				&nbsp;&nbsp; {_('To')}: {frappe.format(getdate(filters.to_date), 'Date')}</p>
			<table class="table table-bordered" style="width: 60%">
				{fleet_rows}
			</table>
			<h5 style="margin-top: 15px;">{_('Certificate Details')}</h5>
			<table class="table table-bordered">
				<tr>
					<td><b>{_('Certificate Type')}</b></td>
					<td><b>{_('Certificate Number')}</b></td>
					<td><b>{_('Issue Date')}</b></td>
					<td><b>{_('Expiry Date')}</b></td>
					<td><b>{_('Status')}</b></td>
				</tr>
				{cert_rows_html}
			</table>
			<h5 style="margin-top: 15px;">{_('Services and Maintenance Done')}</h5>
		</div>
	"""


def get_columns():
	return [
		{"label": _("Job Card No"), "fieldname": "name", "fieldtype": "Link", "options": "Fleet MS Job Card", "width": 160},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Type of Maintenance"), "fieldname": "type_of_maintenance", "fieldtype": "Data", "width": 140},
		{"label": _("Status"), "fieldname": "job_card_status", "fieldtype": "Data", "width": 100},
		{"label": _("Job Allocation"), "fieldname": "job_allocation", "fieldtype": "Data", "width": 110},
		{"label": _("Dealer"), "fieldname": "dealer", "fieldtype": "Data", "width": 120},
		{"label": _("Tasks Done"), "fieldname": "tasks_done", "fieldtype": "Data", "width": 280},
		{"label": _("Total Cost"), "fieldname": "total_job_card_cost", "fieldtype": "Currency", "width": 110},
	]
