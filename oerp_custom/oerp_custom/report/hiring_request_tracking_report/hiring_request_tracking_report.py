# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Hiring Request Tracking Report.

One row per Purchase Receipt Item, tracing that line all the way back up
the chain it came from. Two flows:

    Fleet Hiring Request -> Hiring Contract -> Hiring Receipt -> Purchase Receipt
    Material Request (By Hiring) -> Vendor Contract -> Blanket Order -> Purchase Order
        -> Hiring Receipt -> Purchase Receipt

The request column holds the Fleet Hiring Request or the Material Request, the contract column
the Hiring Contract or the Vendor Contract (Dynamic Links, so each opens its own document).
From Date/To Date (both optional) filter on the request's date (Request Date / Material Request
Date), not the Purchase Receipt's — a request with no Purchase Receipt yet simply won't have a
row, since this report is specifically about what's reached that far.

Only submitted (non-cancelled) Purchase Receipts are included.
"""

import frappe


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{"label": "Request Type", "fieldname": "request_doctype", "fieldtype": "Data", "width": 130},
		{"label": "Fleet Hiring Request", "fieldname": "fleet_hiring_request", "fieldtype": "Dynamic Link", "options": "request_doctype", "width": 170},
		{"label": "FHR Status", "fieldname": "fhr_status", "fieldtype": "Data", "width": 100},
		{"label": "Request Date", "fieldname": "request_date", "fieldtype": "Date", "width": 100},
		{"label": "Cost Center", "fieldname": "cost_center", "fieldtype": "Link", "options": "Cost Center", "width": 120},
		{"label": "Requested By", "fieldname": "requested_by", "fieldtype": "Link", "options": "User", "width": 120},
		{"label": "Contract Type", "fieldname": "contract_doctype", "fieldtype": "Data", "width": 120},
		{"label": "Hiring Contract", "fieldname": "hiring_contract", "fieldtype": "Dynamic Link", "options": "contract_doctype", "width": 170},
		{"label": "Vendor", "fieldname": "vendor_name", "fieldtype": "Data", "width": 140},
		{"label": "Purchase Order", "fieldname": "purchase_order", "fieldtype": "Link", "options": "Purchase Order", "width": 140},
		{"label": "Hiring Receipt", "fieldname": "hiring_receipt", "fieldtype": "Link", "options": "Hiring Receipt", "width": 150},
		{"label": "HR Status", "fieldname": "hr_status", "fieldtype": "Data", "width": 100},
		{"label": "Service Month", "fieldname": "service_month", "fieldtype": "Data", "width": 100},
		{"label": "Service Year", "fieldname": "service_year", "fieldtype": "Int", "width": 90},
		{"label": "Purchase Receipt", "fieldname": "purchase_receipt", "fieldtype": "Link", "options": "Purchase Receipt", "width": 150},
		{"label": "PR Posting Date", "fieldname": "posting_date", "fieldtype": "Date", "width": 110},
		{"label": "Equipment", "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 130},
		{"label": "Equipment Name", "fieldname": "item_name", "fieldtype": "Data", "width": 160},
		{"label": "UOM", "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 80},
		{"label": "Qty", "fieldname": "qty", "fieldtype": "Float", "width": 90},
		{"label": "Rate", "fieldname": "rate", "fieldtype": "Currency", "options": "currency", "width": 100},
		{"label": "Total Amount", "fieldname": "total_amount", "fieldtype": "Currency", "options": "currency", "width": 110},
		{"label": "OT Amount", "fieldname": "ot_amount", "fieldtype": "Currency", "options": "currency", "width": 100},
		{"label": "Deduction Amount", "fieldname": "deduction_amount", "fieldtype": "Currency", "options": "currency", "width": 120},
		{"label": "Net Amount", "fieldname": "net_amount", "fieldtype": "Currency", "options": "currency", "width": 110},
		{"label": "VAT Amount", "fieldname": "vat_amount", "fieldtype": "Currency", "options": "currency", "width": 100},
		{"label": "Net Amount (Incl. VAT)", "fieldname": "net_amount_with_vat", "fieldtype": "Currency", "options": "currency", "width": 140},
	]


PR_ITEM_FIELDS = """
			pr.name AS purchase_receipt,
			pr.posting_date AS posting_date,
			pri.item_code AS item_code,
			pri.item_name AS item_name,
			pri.uom AS uom,
			pri.qty AS qty,
			pri.rate AS rate,
			pri.custom_total_amount AS total_amount,
			pri.custom_ot_amount AS ot_amount,
			pri.custom_deduction_amount AS deduction_amount,
			pri.custom_net_amount AS net_amount,
			pri.custom_vat_amount AS vat_amount,
			pri.custom_net_amount_with_vat AS net_amount_with_vat,
			pri.idx AS item_idx"""


def get_data(filters):
	values = {}
	fhr_dates, mr_dates = [], []
	if filters.get("from_date"):
		fhr_dates.append("fhr.request_date >= %(from_date)s")
		mr_dates.append("mr.transaction_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		fhr_dates.append("fhr.request_date <= %(to_date)s")
		mr_dates.append("mr.transaction_date <= %(to_date)s")
		values["to_date"] = filters.to_date
	fhr_where = " AND ".join(["pr.docstatus = 1", *fhr_dates])
	# a hiring request: Material Request ticked By Hiring, or its Vendor Contract is a Hiring one
	hiring = "vc.service_type = 'Hiring'"
	if frappe.db.has_column("Material Request", "custom_by_hiring_"):
		hiring = f"(mr.custom_by_hiring_ = 1 OR {hiring})"
	mr_where = " AND ".join(["pr.docstatus = 1", "ifnull(hr.purchase_order, '') != ''", hiring, *mr_dates])

	return frappe.db.sql(
		f"""
		SELECT * FROM (
		SELECT
			'Fleet Hiring Request' AS request_doctype,
			fhr.name AS fleet_hiring_request,
			fhr.workflow_state AS fhr_status,
			fhr.request_date AS request_date,
			fhr.cost_center AS cost_center,
			fhr.requested_by AS requested_by,
			'Hiring Contract' AS contract_doctype,
			hc.name AS hiring_contract,
			hc.vendor_name AS vendor_name,
			hc.purchase_order AS purchase_order,
			hr.name AS hiring_receipt,
			hr.workflow_state AS hr_status,
			hr.service_month AS service_month,
			hr.service_year AS service_year,
			{PR_ITEM_FIELDS}
		FROM `tabPurchase Receipt Item` pri
		INNER JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
		INNER JOIN `tabHiring Receipt` hr ON hr.name = pr.custom_hiring_receipt
		INNER JOIN `tabHiring Contract` hc ON hc.name = hr.hiring_contract
		INNER JOIN `tabFleet Hiring Request` fhr ON fhr.name = hc.fleet_hiring_request
		WHERE {fhr_where}

		UNION ALL

		SELECT
			'Material Request' AS request_doctype,
			mr.name AS fleet_hiring_request,
			coalesce(nullif(mr.workflow_state, ''), mr.status) AS fhr_status,
			mr.transaction_date AS request_date,
			coalesce(nullif(vc.cost_center, ''), pri.cost_center) AS cost_center,
			mr.owner AS requested_by,
			'Vendor Contract' AS contract_doctype,
			vc.name AS hiring_contract,
			vc.vendor_name AS vendor_name,
			hr.purchase_order AS purchase_order,
			hr.name AS hiring_receipt,
			hr.workflow_state AS hr_status,
			hr.service_month AS service_month,
			hr.service_year AS service_year,
			{PR_ITEM_FIELDS}
		FROM `tabPurchase Receipt Item` pri
		INNER JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
		INNER JOIN `tabHiring Receipt` hr ON hr.name = pr.custom_hiring_receipt
		LEFT JOIN `tabPurchase Order Item` poi ON poi.name = pri.purchase_order_item
		INNER JOIN `tabVendor Contract` vc
			ON vc.name = coalesce(nullif(poi.custom_vendor_contract, ''), pr.custom_vendor_contract)
		INNER JOIN `tabMaterial Request` mr ON mr.name = vc.material_request
		WHERE {mr_where}
		) t
		ORDER BY request_date DESC, posting_date DESC, purchase_receipt, item_idx
		""",
		values,
		as_dict=1,
	)
