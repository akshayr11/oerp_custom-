# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Comprehensive Vendor Payment Report.

One row per submitted vendor Payment Entry (payment_type "Pay", party_type
"Supplier") in the period. "Invoices" lists every Payment Entry Reference
row this payment allocated against -- "Invoice No: Allocated Amount" each,
comma-separated -- the actual payment voucher detail, including the case
where one payment is split across several invoices. "OSAmount" sums those
same references' own outstanding_amount -- Payment Entry itself keeps this
as each invoice's own remaining balance *after* this payment's allocation
(confirmed by testing: submitting a payment rewrites each reference's
outstanding_amount to the post-allocation figure), not before -- so this is
already what's left owing on those specific invoices once this payment is
accounted for. Flag if a different "outstanding" is actually wanted (e.g.
the vendor's whole running balance as of To Date), since this one is
scoped to just this payment's own invoices.

GL Acc Code is the Payment Entry's own `paid_to` account (the Payable/
Creditors account this payment cleared against) -- not `paid_from`, since
GL Acc Code is paired with Vendor Category here, both describing the
vendor side of the entry, not the bank/cash side it was paid from.
"""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company or not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set Company, From Date and To Date"))

	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_data(filters):
	conditions = [
		"pe.docstatus = 1",
		"pe.payment_type = 'Pay'",
		"pe.party_type = 'Supplier'",
		"pe.company = %(company)s",
		"pe.posting_date between %(from_date)s and %(to_date)s",
	]
	values = {"company": filters.company, "from_date": filters.from_date, "to_date": filters.to_date}

	if filters.get("vendor"):
		conditions.append("pe.party = %(vendor)s")
		values["vendor"] = filters.vendor

	condition_str = " and ".join(conditions)

	rows = frappe.db.sql(
		f"""
		select
			pe.name as payment_id,
			pe.party as vendor_id,
			pe.party_name as vendor_name,
			pe.posting_date as paymt_date,
			pe.paid_amount as amount_paid,
			sup.supplier_group as vendor_category,
			acc.account_number as gl_acc_code,
			pe.unallocated_amount as adv_amt
		from `tabPayment Entry` pe
		left join `tabSupplier` sup on sup.name = pe.party
		left join `tabAccount` acc on acc.name = pe.paid_to
		where {condition_str}
		order by pe.posting_date, pe.name
		""",
		values,
		as_dict=True,
	)

	if not rows:
		return []

	payment_ids = [r.payment_id for r in rows]
	references = frappe.db.sql(
		"""
		select parent, reference_name, allocated_amount, outstanding_amount
		from `tabPayment Entry Reference`
		where parent in %(payment_ids)s
		order by parent, idx
		""",
		{"payment_ids": tuple(payment_ids)},
		as_dict=True,
	)
	refs_by_payment = {}
	for ref in references:
		refs_by_payment.setdefault(ref.parent, []).append(ref)

	data = []
	for row in rows:
		refs = refs_by_payment.get(row.payment_id, [])
		row.invoices = ", ".join(f"{r.reference_name}: {flt(r.allocated_amount, 3)}" for r in refs) or _("NA")
		row.os_amount = flt(sum(flt(r.outstanding_amount) for r in refs), 3)
		row.amount_paid = flt(row.amount_paid, 3)
		row.adv_amt = flt(row.adv_amt, 3)
		data.append(row)

	return data


def get_columns():
	return [
		{"label": _("Vendor ID"), "fieldname": "vendor_id", "fieldtype": "Link", "options": "Supplier", "width": 100},
		{"label": _("Vendor Name"), "fieldname": "vendor_name", "fieldtype": "Data", "width": 160},
		{"label": _("Payment ID"), "fieldname": "payment_id", "fieldtype": "Link", "options": "Payment Entry", "width": 140},
		{"label": _("Paymt Date"), "fieldname": "paymt_date", "fieldtype": "Date", "width": 100},
		{"label": _("Amount Paid"), "fieldname": "amount_paid", "fieldtype": "Currency", "width": 120},
		{"label": _("Vendor Category"), "fieldname": "vendor_category", "fieldtype": "Link", "options": "Supplier Group", "width": 130},
		{"label": _("GLAcc Code"), "fieldname": "gl_acc_code", "fieldtype": "Data", "width": 100},
		{"label": _("Adv Amt"), "fieldname": "adv_amt", "fieldtype": "Currency", "width": 100},
		{"label": _("Invoices"), "fieldname": "invoices", "fieldtype": "Data", "width": 280},
		{"label": _("OSAmount"), "fieldname": "os_amount", "fieldtype": "Currency", "width": 120},
	]
