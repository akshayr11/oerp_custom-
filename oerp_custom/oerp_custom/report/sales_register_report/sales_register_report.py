# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Sales Register Report.

Reproduces a legacy printed report: every submitted Sales Invoice in the
period, grouped by Customer, with a subtotal per customer and a Grand Total.

"Terms ID" isn't a stored field anywhere -- reverse-engineered from the
legacy report's own sample values, it's simply the number of days between
Invoice Date and Invoice Due Date (e.g. 07 Jan -> 21 Feb is 45 days, and
the legacy sample's Terms ID for that row is 45).

Contract No (custom_sales_contract_number) and PONo (po_no) both show the
legacy report's own "NA" placeholder when blank, matching its sample
output, rather than an empty cell.
"""

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	message = get_message(filters)
	return columns, data, message


def get_data(filters):
	conditions = [
		"si.docstatus = 1",
		"si.company = %(company)s",
		"si.posting_date between %(from_date)s and %(to_date)s",
	]
	values = {"company": filters.company, "from_date": filters.from_date, "to_date": filters.to_date}

	if filters.get("customer"):
		conditions.append("si.customer = %(customer)s")
		values["customer"] = filters.customer

	condition_str = " and ".join(conditions)

	invoices = frappe.db.sql(
		f"""
		select
			si.customer as customer,
			si.customer_name as customer_name,
			si.name as invoice_number,
			si.posting_date as invoice_date,
			si.currency as currency,
			si.due_date as invoice_due_date,
			si.grand_total as invoice_amt,
			si.custom_sales_contract_number as contract_no,
			si.po_no as po_no
		from `tabSales Invoice` si
		where {condition_str}
		order by si.customer, si.posting_date, si.name
		""",
		values,
		as_dict=True,
	)
	if not invoices:
		return []

	data = []
	current_customer = None
	group_total = 0.0
	grand_total = 0.0

	def flush_group():
		if current_customer is not None:
			data.append(_total_row(_("Total for {0}").format(current_customer), group_total))
			data.append({})

	for inv in invoices:
		if inv.customer != current_customer:
			flush_group()
			data.append({"customer": inv.customer, "customer_name": inv.customer_name})
			current_customer = inv.customer
			group_total = 0.0

		terms_id = (getdate(inv.invoice_due_date) - getdate(inv.invoice_date)).days if inv.invoice_due_date else None

		row = {
			"customer": "",
			"customer_name": "",
			"invoice_number": inv.invoice_number,
			"invoice_date": inv.invoice_date,
			"terms_id": terms_id,
			"currency": inv.currency,
			"invoice_due_date": inv.invoice_due_date,
			"invoice_amt": flt(inv.invoice_amt, 3),
			"contract_no": inv.contract_no or _("NA"),
			"po_no": inv.po_no or _("NA"),
		}
		data.append(row)

		group_total += row["invoice_amt"]
		grand_total += row["invoice_amt"]

	flush_group()
	data.append(_total_row(_("Grand Total"), grand_total))

	return data


def _total_row(label, total):
	return {"customer": "", "customer_name": label, "invoice_amt": flt(total, 3)}


def get_columns():
	return [
		{"label": _("Customer ID"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 100},
		{"label": _("Customer Name"), "fieldname": "customer_name", "fieldtype": "Data", "width": 220},
		{
			"label": _("Invoice Number"),
			"fieldname": "invoice_number",
			"fieldtype": "Link",
			"options": "Sales Invoice",
			"width": 140,
		},
		{"label": _("Invoice Date"), "fieldname": "invoice_date", "fieldtype": "Date", "width": 100},
		{"label": _("Terms ID"), "fieldname": "terms_id", "fieldtype": "Int", "width": 80},
		{"label": _("Currency ID"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 90},
		{"label": _("Invoice Due Date"), "fieldname": "invoice_due_date", "fieldtype": "Date", "width": 110},
		{"label": _("Invoice Amt"), "fieldname": "invoice_amt", "fieldtype": "Currency", "width": 120},
		{"label": _("Contract No"), "fieldname": "contract_no", "fieldtype": "Data", "width": 110},
		{"label": _("PONo"), "fieldname": "po_no", "fieldtype": "Data", "width": 110},
	]


def get_message(filters):
	from_date = formatdate(filters.from_date, "dd MMM yyyy") if filters.get("from_date") else ""
	to_date = formatdate(filters.to_date, "dd MMM yyyy") if filters.get("to_date") else ""

	return f"""
		<div style="text-align:center; font-weight:bold; font-size: 16px; margin-bottom:4px;">
			SALES REGISTER
		</div>
		<div style="text-align:center; font-weight:bold; margin-bottom:8px;">
			From {from_date} To {to_date}
		</div>
	"""
