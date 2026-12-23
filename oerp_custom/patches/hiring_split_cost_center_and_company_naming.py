import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPES = ("Equipment Timesheet", "Hiring Receipt")


def company_series(options, abbrs):
	"""The current naming series with the company abbreviation (.ABBR.) at the start:
	ALG/T-L/ETS/.YY./.##### -> .ABBR./T-L/ETS/.YY./.#####, so Al Ghalbi (ALG) keeps its prefix
	and counter and Webware (W) gets W/T-L/ETS/... A series without an abbreviation gets one."""
	series = []
	for line in (options or "").split("\n"):
		line = line.strip()
		if not line:
			continue
		if not line.startswith(".ABBR."):
			abbr = next((a for a in abbrs if line.startswith(a + "/")), None)
			rest = line[len(abbr) :] if abbr else line
			line = ".ABBR." + (rest if rest.startswith("/") else "/" + rest)
		if line not in series:
			series.append(line)
	return "\n".join(series)


def execute():
	"""Naming series by company abbreviation, and the Equipment Timesheet row (and its cost center)
	on the Hiring Receipt rows made before a vehicle could be split between cost centers."""
	# longest first: a company "AL" must not cut the "AL" off "ALG/..."
	abbrs = sorted({a for a in frappe.get_all("Company", pluck="abbr") if a}, key=len, reverse=True)
	for doctype in DOCTYPES:
		# a series set from Customize Form (Property Setter) is what the form uses
		current = frappe.db.get_value(
			"Property Setter",
			{"doc_type": doctype, "field_name": "naming_series", "property": "options"},
			"value",
		)
		if current:
			series = company_series(current, abbrs)
			if series != current:
				make_property_setter(doctype, "naming_series", "options", series, "Text", validate_fields_for_doctype=False)

	from oerp_custom.overrides.hiring_vehicle import find_timesheet_unit

	timesheets = {}
	for row in frappe.get_all(
		"Hiring Receipt Timesheet",
		filters={"parenttype": "Hiring Receipt", "timesheet_detail": ("is", "not set"), "timesheet": ("is", "set")},
		fields=["name", "timesheet", "equipment", "vehicle_number"],
	):
		if row.timesheet not in timesheets:
			timesheets[row.timesheet] = frappe.get_all(
				"Equipment Timesheet Detail",
				filters={"parent": row.timesheet, "parenttype": "Equipment Timesheet"},
				fields=["name", "equipment", "vehicle_number", "cost_center"],
			)
		ts_row = find_timesheet_unit(timesheets[row.timesheet], row.equipment, row.vehicle_number, throw=False)
		if ts_row:
			frappe.db.set_value(
				"Hiring Receipt Timesheet",
				row.name,
				{"timesheet_detail": ts_row.name, "cost_center": ts_row.cost_center},
				update_modified=False,
			)
