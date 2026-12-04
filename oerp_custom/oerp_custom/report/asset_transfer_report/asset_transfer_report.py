# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Asset Transfer Report.

One row per Asset Movement Item row (submitted Asset Movement documents
only) in the given period: which Fixed Asset, Issue/Receipt/Transfer, the
source/target Location, the from/to Employee, and the asset's own Cost
Center (the Asset Movement Item itself carries no per-movement Cost Center
-- it comes from the Asset master, same field used for its depreciation
postings).
"""

import frappe
from frappe import _


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_data(filters):
	conditions = [
		"am.docstatus = 1",
		"am.company = %(company)s",
		# transaction_date is a Datetime -- compare by calendar date only, so a
		# transfer posted later than midnight isn't silently excluded.
		"date(am.transaction_date) between %(from_date)s and %(to_date)s",
	]
	values = {
		"company": filters.company,
		"from_date": filters.from_date,
		"to_date": filters.to_date,
	}

	if filters.get("cost_center"):
		conditions.append("a.cost_center = %(cost_center)s")
		values["cost_center"] = filters.cost_center

	if filters.get("asset"):
		conditions.append("ami.asset = %(asset)s")
		values["asset"] = filters.asset

	if filters.get("purpose"):
		conditions.append("am.purpose = %(purpose)s")
		values["purpose"] = filters.purpose

	condition_str = " and ".join(conditions)

	return frappe.db.sql(
		f"""
		select
			am.name as asset_movement,
			am.transaction_date as transaction_date,
			am.purpose as purpose,
			ami.asset as asset,
			ami.asset_name as asset_name,
			a.cost_center as cost_center,
			ami.source_location as source_location,
			ami.target_location as target_location,
			ami.from_employee as from_employee,
			ami.to_employee as to_employee
		from `tabAsset Movement Item` ami
		join `tabAsset Movement` am on am.name = ami.parent and ami.parenttype = 'Asset Movement'
		left join `tabAsset` a on a.name = ami.asset
		where {condition_str}
		order by am.transaction_date, am.name, ami.idx
		""",
		values,
		as_dict=True,
	)


def get_columns():
	return [
		{"label": _("Date"), "fieldname": "transaction_date", "fieldtype": "Datetime", "width": 150},
		{"label": _("Asset Movement"), "fieldname": "asset_movement", "fieldtype": "Link", "options": "Asset Movement", "width": 150},
		{"label": _("Purpose"), "fieldname": "purpose", "fieldtype": "Data", "width": 110},
		{"label": _("Asset"), "fieldname": "asset", "fieldtype": "Link", "options": "Asset", "width": 140},
		{"label": _("Asset Name"), "fieldname": "asset_name", "fieldtype": "Data", "width": 160},
		{"label": _("Cost Center"), "fieldname": "cost_center", "fieldtype": "Link", "options": "Cost Center", "width": 140},
		{"label": _("From Location"), "fieldname": "source_location", "fieldtype": "Link", "options": "Location", "width": 140},
		{"label": _("To Location"), "fieldname": "target_location", "fieldtype": "Link", "options": "Location", "width": 140},
		{"label": _("From Employee"), "fieldname": "from_employee", "fieldtype": "Link", "options": "Employee", "width": 140},
		{"label": _("To Employee"), "fieldname": "to_employee", "fieldtype": "Link", "options": "Employee", "width": 140},
	]
