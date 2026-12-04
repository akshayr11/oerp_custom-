# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Revenue Expenses Report.

A Profit & Loss style report for one period: the Revenue (Income) account
tree, then the Expense account tree -- each with group rollup and indent --
followed by a Total Income row, a Total Expenses row and a Net Profit /
(Loss) row.

Self-contained in the same style as Costcenter Distribution Report: one GL
Entry query per section and its own simple accumulate_values_into_parents,
reusing filter_accounts / filter_out_zero_value_rows / validate_filters /
get_zero_cutoff from core rather than reimplementing those.

Period Closing Voucher entries are excluded, same as core's own Profit and
Loss Statement (ignore_closing_entries=True) -- a closing voucher zeroes
Income/Expense into Retained Earnings at year end, and including it here
would wipe out the very figures this report exists to show for a year
that's already been closed.
"""

import frappe
from frappe import _
from frappe.utils import flt

import erpnext
from erpnext.accounts.report.financial_statements import filter_accounts, filter_out_zero_value_rows
from erpnext.accounts.report.trial_balance.trial_balance import validate_filters
from erpnext.accounts.utils import get_zero_cutoff


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	company_currency = erpnext.get_company_currency(filters.company)

	income_rows, income_total = get_section(filters, "Income", "Credit", company_currency)
	expense_rows, expense_total = get_section(filters, "Expense", "Debit", company_currency)

	data = []
	data.extend(income_rows)
	data.append(_total_row(_("Total Income"), income_total, company_currency))
	data.append({})
	data.extend(expense_rows)
	data.append(_total_row(_("Total Expenses"), expense_total, company_currency))
	data.append({})
	data.append(_total_row(_("Net Profit / (Loss)"), income_total - expense_total, company_currency))

	return get_columns(), data


def get_section(filters, root_type, balance_must_be, company_currency):
	"""One root_type's account tree (Income or Expense) for the period, each
	row's amount signed so a normal balance for that root_type shows positive.
	Returns (rows, section_total) -- the total is the sum of top-level (no
	parent_account) rows only, so it isn't double-counted against their
	already-rolled-up children.
	"""
	acc = frappe.db.sql(
		"""
		select name, account_number, parent_account, lft, rgt, root_type,
			report_type, account_name, include_in_gross, account_type, is_group
		from `tabAccount`
		where company=%s and root_type=%s
		order by lft""",
		(filters.company, root_type),
		as_dict=True,
	)
	if not acc:
		return [], 0.0

	accounts, accounts_by_name, parent_children_map = filter_accounts(acc)

	leaf_accounts = [d.name for d in accounts if not d.is_group]
	if filters.get("account"):
		# narrows to just that one account -- if it isn't in this root_type's
		# own tree, leaf_accounts becomes empty and this section is skipped.
		leaf_accounts = [a for a in leaf_accounts if a == filters.account]
	if leaf_accounts:
		gl_entries = frappe.db.sql(
			"""
			select account, debit, credit
			from `tabGL Entry`
			where company=%(company)s
			and account in %(accounts)s
			and posting_date >= %(from_date)s
			and posting_date <= %(to_date)s
			and is_cancelled = 0
			and voucher_type != 'Period Closing Voucher'
			""",
			{
				"company": filters.company,
				"accounts": tuple(leaf_accounts),
				"from_date": filters.from_date,
				"to_date": filters.to_date,
			},
			as_dict=True,
		)
		for entry in gl_entries:
			d = accounts_by_name.get(entry.account)
			if d:
				d["amount"] = d.get("amount", 0.0) + flt(entry.debit) - flt(entry.credit)

	_accumulate_values_into_parents(accounts, accounts_by_name)

	rows = _prepare_data(accounts, balance_must_be, company_currency)
	rows = filter_out_zero_value_rows(rows, parent_children_map)

	total = sum(flt(r["amount"]) for r in rows if not r.get("parent_account"))
	return rows, total


def _accumulate_values_into_parents(accounts, accounts_by_name):
	"""Accumulate children's values into parent accounts (the ledger
	account hierarchy) -- same convention as the other reports in this app."""
	for d in reversed(accounts):
		if d.parent_account:
			accounts_by_name[d.parent_account]["amount"] = accounts_by_name[d.parent_account].get(
				"amount", 0.0
			) + d.get("amount", 0.0)


def _prepare_data(accounts, balance_must_be, company_currency):
	data = []
	for d in accounts:
		amount = flt(d.get("amount", 0.0), 3)
		if balance_must_be == "Credit":
			# the running total above is (debit - credit); a normal Income
			# balance is credit-heavy, so flip the sign to show it positive.
			amount *= -1

		data.append(
			{
				"account": d.name,
				"account_name": f"{d.account_number} - {d.account_name}" if d.account_number else d.account_name,
				"parent_account": d.parent_account,
				"is_group": d.is_group,
				"indent": d.indent,
				"currency": company_currency,
				"amount": amount,
				"has_value": abs(amount) >= get_zero_cutoff(company_currency),
			}
		)
	return data


def _total_row(label, amount, company_currency):
	return {
		"account": f"'{label}'",
		"account_name": label,
		"currency": company_currency,
		"amount": flt(amount, 3),
		"is_group": 0,
	}


def get_columns():
	return [
		{"fieldname": "account", "label": _("Account"), "fieldtype": "Link", "options": "Account", "width": 300},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
		{"fieldname": "amount", "label": _("Amount"), "fieldtype": "Currency", "options": "currency", "width": 160},
	]
