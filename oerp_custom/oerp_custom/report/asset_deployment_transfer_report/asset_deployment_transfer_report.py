# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Asset Deployment/Transfer Report.

One row per Asset Movement Item line (every asset carried by an Asset
Movement document), joined to its own Asset for description/category/brand/
model/serial no/vehicle no/book value and to that Asset's own Item for
Brand and Item Group.

Beyond the legacy columns, this also carries Location From/To and Custodian
From/To straight from Asset Movement Item's own existing source_location /
target_location / from_employee / to_employee fields, and Cost Center
From/To from the new custom_cost_center_from/to fields on the same child
table (added for this report -- nothing else in the data model snapshots a
Cost Center change per transfer the way Location/Custodian already did).

"Status" is this document's own docstatus (Draft / Submitted / Cancelled) --
the legacy report's "SentForAppr" style workflow states don't exist on this
app's Asset Movement, which is a plain Draft/Submit document. "Receipt
Status" from the legacy report is dropped for the same reason: nothing in
the current data model tracks a separate receipt-acknowledgement step.
"""

import frappe
from frappe import _
from frappe.utils import flt, formatdate

DOCSTATUS_LABEL = {0: "Draft", 1: "Submitted", 2: "Cancelled"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company or not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set Company, From Date and To Date"))

	columns = get_columns()
	data = get_data(filters)
	message = get_message(filters)
	return columns, data, message


def get_data(filters):
	conditions = [
		"am.company = %(company)s",
		"am.docstatus != 2",
		"am.transaction_date >= %(from_date)s",
		"am.transaction_date <= %(to_date)s",
	]
	values = {"company": filters.company, "from_date": filters.from_date, "to_date": filters.to_date}

	if filters.get("asset"):
		conditions.append("ami.asset = %(asset)s")
		values["asset"] = filters.asset

	if filters.get("asset_category"):
		conditions.append("ast.asset_category = %(asset_category)s")
		values["asset_category"] = filters.asset_category

	if filters.get("cost_center"):
		conditions.append("(ami.custom_cost_center_from = %(cost_center)s or ami.custom_cost_center_to = %(cost_center)s)")
		values["cost_center"] = filters.cost_center

	if filters.get("location"):
		conditions.append("(ami.source_location = %(location)s or ami.target_location = %(location)s)")
		values["location"] = filters.location

	condition_str = " and ".join(conditions)

	rows = frappe.db.sql(
		f"""
		select
			am.name as asset_transfer_no,
			am.transaction_date as date_trn,
			am.docstatus as docstatus,
			am.custom_remarks as remarks,
			ast.name as asset,
			ast.asset_name as asset_det_desc,
			item.brand as brand,
			ast.custom_model as model,
			ast.custom_serial_no as serial_no,
			ast.custom_vehicle_number as vehicle_no,
			ami.custom_cost_center_from as cost_center_from,
			ami.custom_cost_center_to as cost_center_to,
			ami.source_location as location_from,
			ami.target_location as location_to,
			ami.from_employee as custodian_from,
			ami.to_employee as custodian_to,
			ast.asset_category as category,
			item.item_group as item_group,
			ast.value_after_depreciation as current_book_value
		from `tabAsset Movement Item` ami
		inner join `tabAsset Movement` am on am.name = ami.parent
		inner join `tabAsset` ast on ast.name = ami.asset
		left join `tabItem` item on item.name = ast.item_code
		where {condition_str}
		order by am.transaction_date, am.name, ami.idx
		""",
		values,
		as_dict=True,
	)

	for row in rows:
		row.status = _(DOCSTATUS_LABEL.get(row.pop("docstatus"), ""))
		row.current_book_value = flt(row.current_book_value, 3)

	return rows


def get_message(filters):
	period = f"{formatdate(filters.from_date, 'dd MMM yyyy')} TO {formatdate(filters.to_date, 'dd MMM yyyy')}"
	return f"""
		<div style="text-align:center; font-weight:bold; margin-bottom:8px;">
			{_("ASSET DEPLOYMENT FROM")} {formatdate(filters.from_date, 'dd MMM yyyy')}
			&nbsp;&nbsp;{_("TO")} {formatdate(filters.to_date, 'dd MMM yyyy')}
		</div>
	"""


def get_columns():
	return [
		{"label": _("Asset Transfer No"), "fieldname": "asset_transfer_no", "fieldtype": "Link", "options": "Asset Movement", "width": 130},
		{"label": _("Date Trn"), "fieldname": "date_trn", "fieldtype": "Date", "width": 100},
		{"label": _("Asset"), "fieldname": "asset", "fieldtype": "Link", "options": "Asset", "width": 100},
		{"label": _("Asset Det Desc"), "fieldname": "asset_det_desc", "fieldtype": "Data", "width": 220},
		{"label": _("Brand"), "fieldname": "brand", "fieldtype": "Link", "options": "Brand", "width": 100},
		{"label": _("Model"), "fieldname": "model", "fieldtype": "Data", "width": 110},
		{"label": _("Serial No"), "fieldname": "serial_no", "fieldtype": "Data", "width": 110},
		{"label": _("Vehicle No"), "fieldname": "vehicle_no", "fieldtype": "Data", "width": 100},
		{"label": _("CostCenter From"), "fieldname": "cost_center_from", "fieldtype": "Link", "options": "Cost Center", "width": 130},
		{"label": _("CostCenter To"), "fieldname": "cost_center_to", "fieldtype": "Link", "options": "Cost Center", "width": 130},
		{"label": _("Location From"), "fieldname": "location_from", "fieldtype": "Link", "options": "Location", "width": 130},
		{"label": _("Location To"), "fieldname": "location_to", "fieldtype": "Link", "options": "Location", "width": 130},
		{"label": _("Custodian From"), "fieldname": "custodian_from", "fieldtype": "Link", "options": "Employee", "width": 130},
		{"label": _("Custodian To"), "fieldname": "custodian_to", "fieldtype": "Link", "options": "Employee", "width": 130},
		{"label": _("Remarks"), "fieldname": "remarks", "fieldtype": "Data", "width": 150},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
		{"label": _("Category"), "fieldname": "category", "fieldtype": "Link", "options": "Asset Category", "width": 100},
		{"label": _("Group"), "fieldname": "item_group", "fieldtype": "Link", "options": "Item Group", "width": 100},
		{"label": _("Current Book Value"), "fieldname": "current_book_value", "fieldtype": "Currency", "width": 140},
	]
