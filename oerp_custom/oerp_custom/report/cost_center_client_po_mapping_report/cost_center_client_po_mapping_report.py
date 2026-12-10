# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Cost Center Client PO Mapping Report.

One row per posted GL Entry line (any voucher type) in the given period,
grouped by Cost Center with a subtotal row per group and a grand total at
the end. "Client PO No" comes from whichever of these the GL line's own
voucher actually carries:
  - Sales Invoice -> its own po_no field ("Customer's Purchase Order")
  - Stock Entry -> its own custom_client_po field (Link to Client PO,
    oerp_custom.oerp_custom.doctype.client_po -- set on the Material Issue
    screen, always scoped to the entry's own Cost Center, enforced by
    oerp_custom.overrides.stock_entry.validate_client_po_cost_center)
Every other voucher type leaves it blank, since none of them carry an
equivalent reference. Narration and Item Narration both come from GL
Entry's own `remarks` -- GL Entry has no separate item-level narration
field of its own.

The Cost Center and Account filters roll up their tree (lft/rgt range,
same approach as oerp_custom.oerp_custom.report.costcenter_distribution_report):
picking a parent/group node includes every descendant's GL lines too, not
just lines posted directly against that exact node.
"""

import frappe
from frappe.utils import flt, formatdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	message = get_message(filters)
	return columns, data, message


def get_columns():
	return [
		{"label": "CostCenter", "fieldname": "cost_center", "fieldtype": "Data", "width": 160},
		{"label": "Client PONo", "fieldname": "client_po_no", "fieldtype": "Data", "width": 110},
		{"label": "GLAccCode", "fieldname": "gl_acc_code", "fieldtype": "Data", "width": 100},
		{"label": "GLAcc Desc", "fieldname": "gl_acc_desc", "fieldtype": "Data", "width": 160},
		{"label": "Trans Type", "fieldname": "trans_type", "fieldtype": "Data", "width": 120},
		{"label": "Trans Date", "fieldname": "trans_date", "fieldtype": "Date", "width": 100},
		{"label": "Trans No", "fieldname": "trans_no", "fieldtype": "Dynamic Link", "options": "trans_type", "width": 140},
		{"label": "Narration", "fieldname": "narration", "fieldtype": "Data", "width": 180},
		{"label": "Item Narration", "fieldname": "item_narration", "fieldtype": "Data", "width": 180},
		{"label": "Trans Amt", "fieldname": "trans_amt", "fieldtype": "Currency", "width": 130},
	]


def get_data(filters):
	conditions = [
		"gle.company = %(company)s",
		"gle.posting_date BETWEEN %(from_date)s AND %(to_date)s",
		"gle.is_cancelled = 0",
		"(COALESCE(si.po_no, se.custom_client_po, '') != '')",
	]
	values = {
		"company": filters.company,
		"from_date": filters.from_date,
		"to_date": filters.to_date,
	}

	if filters.get("cost_center"):
		lft, rgt = frappe.db.get_value("Cost Center", filters.cost_center, ["lft", "rgt"])
		conditions.append(
			"gle.cost_center in (select name from `tabCost Center` where lft >= %(cc_lft)s and rgt <= %(cc_rgt)s)"
		)
		values["cc_lft"] = lft
		values["cc_rgt"] = rgt

	if filters.get("account"):
		lft, rgt = frappe.db.get_value("Account", filters.account, ["lft", "rgt"])
		conditions.append(
			"gle.account in (select name from `tabAccount` where lft >= %(acc_lft)s and rgt <= %(acc_rgt)s)"
		)
		values["acc_lft"] = lft
		values["acc_rgt"] = rgt

	condition_str = " AND ".join(conditions)

	rows = frappe.db.sql(
		f"""
		SELECT
			gle.cost_center AS cost_center,
			COALESCE(si.po_no, se.custom_client_po) AS client_po_no,
			acc.account_number AS gl_acc_code,
			acc.account_name AS gl_acc_desc,
			gle.voucher_type AS trans_type,
			gle.posting_date AS trans_date,
			gle.voucher_no AS trans_no,
			gle.remarks AS narration,
			gle.remarks AS item_narration,
			(gle.debit - gle.credit) AS trans_amt
		FROM `tabGL Entry` gle
		LEFT JOIN `tabAccount` acc ON acc.name = gle.account
		LEFT JOIN `tabSales Invoice` si
			ON si.name = gle.voucher_no AND gle.voucher_type = 'Sales Invoice'
		LEFT JOIN `tabStock Entry` se
			ON se.name = gle.voucher_no AND gle.voucher_type = 'Stock Entry'
		WHERE {condition_str}
		ORDER BY gle.cost_center, gle.posting_date, gle.name
		""",
		values,
		as_dict=True,
	)

	data = []
	grand_total = 0.0
	group_cc = None
	group_total = 0.0
	group_started = False

	for row in rows:
		cc = row.cost_center or "(No Cost Center)"

		if not group_started:
			group_cc = cc
			group_started = True
		elif cc != group_cc:
			data.append({"cost_center": "", "narration": f"Total for {group_cc}", "trans_amt": group_total})
			group_cc = cc
			group_total = 0.0

		row.cost_center = cc
		data.append(row)
		group_total += flt(row.trans_amt)
		grand_total += flt(row.trans_amt)

	if group_started:
		data.append({"cost_center": "", "narration": f"Total for {group_cc}", "trans_amt": group_total})
		data.append({"cost_center": "", "narration": "Grand Total", "trans_amt": grand_total})

	return data


def get_message(filters):
	period = f"{formatdate(filters.from_date, 'dd MMM yyyy')} TO {formatdate(filters.to_date, 'dd MMM yyyy')}"
	cost_center = filters.get("cost_center") or "All"
	account = filters.get("account") or "All"

	return f"""
		<div style="text-align:center; font-weight:bold; margin-bottom:8px;">
			COST CENTER REPORT FOR THE PERIOD OF {period}
		</div>
		<div style="display:flex; justify-content:space-between; border-top:1px solid #d1d8dd; border-bottom:1px solid #d1d8dd; padding:4px 0;">
			<span>COST CENTER : {cost_center}</span>
			<span>ACC Code: {account}</span>
		</div>
	"""
