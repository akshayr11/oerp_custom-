# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Post Dated Cheques issued and received.

A cheque is post dated when its date (Cheque / Reference Date) is after the document's posting
date. Taken from submitted Payment Entries and Journal Entries. A Journal Entry shows one line per
party on it; without a party (salaries), one per bank account, and none if it was paid in cash.

Status: Paid once the bank clearance date is set (Bank Clearance / Bank Reconciliation), else
Unpaid, including a cheque whose date has passed but which the bank has not cleared.
"""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if filters.from_date and filters.to_date and filters.from_date > filters.to_date:
		frappe.throw(_("Cheque Date From cannot be after Cheque Date To."))
	rows = get_payment_entries(filters) + get_journal_entries(filters)
	for row in rows:
		row.status = "Paid" if row.clearance_date else "Unpaid"
	for field in ("cheque_type", "status", "party_type", "party"):
		if filters.get(field):
			rows = [row for row in rows if row.get(field) == filters.get(field)]
	rows.sort(key=lambda row: (row.cheque_date, row.doc_no))
	return get_columns(), rows


def get_columns():
	return [
		{"label": _("Cheque No"), "fieldname": "cheque_no", "fieldtype": "Data", "width": 130},
		{"label": _("Cheque Date"), "fieldname": "cheque_date", "fieldtype": "Date", "width": 110},
		{"label": _("Issued / Received"), "fieldname": "cheque_type", "fieldtype": "Data", "width": 125},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 85},
		{"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "options": "currency", "width": 130},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
		{"label": _("Party Type"), "fieldname": "party_type", "fieldtype": "Data", "width": 110},
		{"label": _("Party Name"), "fieldname": "party_name", "fieldtype": "Data", "width": 220},
		{"label": _("Doc Type"), "fieldname": "doc_type", "fieldtype": "Data", "width": 120},
		{"label": _("Doc No"), "fieldname": "doc_no", "fieldtype": "Dynamic Link", "options": "doc_type", "width": 190},
		{"label": _("Doc Date"), "fieldname": "doc_date", "fieldtype": "Date", "width": 110},
	]


def date_conditions(filters, date_field):
	conditions = ""
	if filters.from_date:
		conditions += f" and {date_field} >= %(from_date)s"
	if filters.to_date:
		conditions += f" and {date_field} <= %(to_date)s"
	return conditions


def get_payment_entries(filters):
	# the cheque is written in the bank account's currency: paid_from when issued, paid_to when received
	return frappe.db.sql(
		f"""
		select
			pe.reference_no as cheque_no, pe.reference_date as cheque_date,
			if(pe.payment_type = 'Receive', 'Received', 'Issued') as cheque_type,
			if(pe.payment_type = 'Receive', pe.paid_to_account_currency, pe.paid_from_account_currency) as currency,
			if(pe.payment_type = 'Receive', pe.received_amount, pe.paid_amount) as amount,
			pe.clearance_date, pe.party_type, pe.party, ifnull(pe.party_name, pe.party) as party_name,
			'Payment Entry' as doc_type, pe.name as doc_no, pe.posting_date as doc_date
		from `tabPayment Entry` pe
		where pe.docstatus = 1 and pe.company = %(company)s and ifnull(pe.reference_no, '') != ''
			and pe.reference_date > pe.posting_date
			{date_conditions(filters, "pe.reference_date")}
		""",
		filters,
		as_dict=True,
	)


def get_journal_entries(filters):
	return get_party_lines(filters) + get_bank_lines(filters)


def get_bank_lines(filters):
	"""Journal Entries without any party: the bank account lines."""
	return frappe.db.sql(
		f"""
		select
			je.cheque_no, je.cheque_date, if(sum(jea.credit_in_account_currency - jea.debit_in_account_currency) > 0,
				'Issued', 'Received') as cheque_type,
			jea.account_currency as currency,
			abs(sum(jea.credit_in_account_currency - jea.debit_in_account_currency)) as amount,
			je.clearance_date, null as party_type, null as party, je.pay_to_recd_from as party_name,
			'Journal Entry' as doc_type, je.name as doc_no, je.posting_date as doc_date
		from `tabJournal Entry` je
		inner join `tabJournal Entry Account` jea on jea.parent = je.name
		inner join `tabAccount` acc on acc.name = jea.account and acc.account_type = 'Bank'
		where je.docstatus = 1 and je.company = %(company)s and ifnull(je.cheque_no, '') != ''
			and je.cheque_date > je.posting_date
			and not exists (
				select 1 from `tabJournal Entry Account` p where p.parent = je.name and ifnull(p.party, '') != ''
			)
			{date_conditions(filters, "je.cheque_date")}
		group by je.name, jea.account
		having amount > 0
		""",
		filters,
		as_dict=True,
	)


def get_party_lines(filters):
	lines = frappe.db.sql(
		f"""
		select
			je.name, je.cheque_no, je.cheque_date, je.clearance_date, je.posting_date,
			jea.party_type, jea.party, jea.account_currency,
			sum(jea.debit_in_account_currency - jea.credit_in_account_currency) as net
		from `tabJournal Entry` je
		inner join `tabJournal Entry Account` jea on jea.parent = je.name
		where je.docstatus = 1 and je.company = %(company)s and ifnull(je.cheque_no, '') != ''
			and je.cheque_date > je.posting_date and ifnull(jea.party, '') != ''
			{date_conditions(filters, "je.cheque_date")}
		group by je.name, jea.party_type, jea.party, jea.account_currency
		""",
		filters,
		as_dict=True,
	)
	return [
		frappe._dict(
			cheque_no=line.cheque_no,
			cheque_date=line.cheque_date,
			# party debited = we paid them
			cheque_type="Issued" if line.net > 0 else "Received",
			currency=line.account_currency,
			amount=abs(flt(line.net)),
			clearance_date=line.clearance_date,
			party_type=line.party_type,
			party=line.party,
			party_name=get_party_name(line.party_type, line.party),
			doc_type="Journal Entry",
			doc_no=line.name,
			doc_date=line.posting_date,
		)
		for line in lines
		if flt(line.net)
	]


def get_party_name(party_type, party):
	title_field = {"Shareholder": "title"}.get(party_type, f"{frappe.scrub(party_type)}_name")
	if frappe.get_meta(party_type).has_field(title_field):
		return frappe.get_cached_value(party_type, party, title_field) or party
	return party
