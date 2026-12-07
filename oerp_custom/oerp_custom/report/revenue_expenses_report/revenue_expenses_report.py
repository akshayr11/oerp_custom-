# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Revenue Expenses Report.

A Profit & Loss style report for one period: the Revenue (Income) account
tree, then the Expense account tree -- each with group rollup and indent --
followed by a Total Income row, a Total Expenses row and a Net Profit /
(Loss) row.

With the "Monthly Breakup" filter checked, each row instead shows one
column per calendar month across the From/To Date range (same idea as
core's own Deferred Revenue and Expense report), computed from a single GL
Entry query per section -- a GL entry is bucketed by its own posting_date's
"%b_%Y", which always lands inside the one get_period_list() bucket for
that calendar month, so there's no need for a second, per-bucket query.

Self-contained in the same style as Costcenter Distribution Report: one GL
Entry query per section and its own simple accumulate_values_into_parents,
reusing filter_accounts / filter_out_zero_value_rows / validate_filters /
get_zero_cutoff / get_period_list from core rather than reimplementing those.

Period Closing Voucher entries are excluded, same as core's own Profit and
Loss Statement (ignore_closing_entries=True) -- a closing voucher zeroes
Income/Expense into Retained Earnings at year end, and including it here
would wipe out the very figures this report exists to show for a year
that's already been closed.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

import erpnext
from erpnext.accounts.report.financial_statements import (
	filter_accounts,
	filter_out_zero_value_rows,
	get_period_list,
)
from erpnext.accounts.report.trial_balance.trial_balance import validate_filters
from erpnext.accounts.utils import get_zero_cutoff


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	company_currency = erpnext.get_company_currency(filters.company)
	periods = get_periods(filters)

	income_rows, income_totals = get_section(filters, "Income", "Credit", company_currency, periods)
	expense_rows, expense_totals = get_section(filters, "Expense", "Debit", company_currency, periods)

	data = []
	data.extend(income_rows)
	data.append(_total_row(_("Total Income"), income_totals, company_currency, periods))
	data.append({})
	data.extend(expense_rows)
	data.append(_total_row(_("Total Expenses"), expense_totals, company_currency, periods))
	data.append({})
	net = {p["key"]: flt(income_totals.get(p["key"]), 3) - flt(expense_totals.get(p["key"]), 3) for p in periods}
	data.append(_total_row(_("Net Profit / (Loss)"), net, company_currency, periods))

	return get_columns(periods), data


def get_periods(filters):
	"""One bucket (key "amount") for the plain report, or one bucket per
	calendar month when the Monthly Breakup filter is checked. Monthly keys
	match get_period_list's own "%b_%Y" scheme, so a GL entry can be
	bucketed straight from its own posting_date without a second lookup.
	"""
	if not cint(filters.get("monthly")):
		return [{"key": "amount", "label": _("Amount")}]

	period_list = get_period_list(
		None,
		None,
		filters.from_date,
		filters.to_date,
		filter_based_on="Date Range",
		periodicity="Monthly",
		company=filters.company,
		ignore_fiscal_year=True,
	)
	return [{"key": p.key, "label": p.label} for p in period_list]


def get_section(filters, root_type, balance_must_be, company_currency, periods):
	"""One root_type's account tree (Income or Expense) for the period, each
	row's amount(s) signed so a normal balance for that root_type shows
	positive. Returns (rows, section_totals) -- section_totals is a
	{period_key: total} dict summed over top-level (no parent_account) rows
	only, so it isn't double-counted against their already-rolled-up
	children.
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
		return [], {p["key"]: 0.0 for p in periods}

	accounts, accounts_by_name, parent_children_map = filter_accounts(acc)

	leaf_accounts = [d.name for d in accounts if not d.is_group]
	if filters.get("account"):
		# narrows to just that one account -- if it isn't in this root_type's
		# own tree, leaf_accounts becomes empty and this section is skipped.
		leaf_accounts = [a for a in leaf_accounts if a == filters.account]

	monthly = cint(filters.get("monthly"))
	if leaf_accounts:
		gl_entries = frappe.db.sql(
			"""
			select account, posting_date, debit, credit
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
			if not d:
				continue
			key = getdate(entry.posting_date).strftime("%b_%Y").lower() if monthly else "amount"
			amounts = d.setdefault("amounts", {})
			amounts[key] = amounts.get(key, 0.0) + flt(entry.debit) - flt(entry.credit)

	_accumulate_values_into_parents(accounts, accounts_by_name, periods)

	rows = _prepare_data(accounts, balance_must_be, company_currency, periods)
	rows = filter_out_zero_value_rows(rows, parent_children_map)

	totals = {}
	for p in periods:
		totals[p["key"]] = sum(flt(r.get(p["key"], 0.0)) for r in rows if not r.get("parent_account"))
	return rows, totals


def _accumulate_values_into_parents(accounts, accounts_by_name, periods):
	"""Accumulate children's values into parent accounts (the ledger
	account hierarchy) -- same convention as the other reports in this app."""
	keys = [p["key"] for p in periods]
	for d in reversed(accounts):
		if d.parent_account:
			parent_amounts = accounts_by_name[d.parent_account].setdefault("amounts", {})
			child_amounts = d.get("amounts", {})
			for key in keys:
				parent_amounts[key] = parent_amounts.get(key, 0.0) + child_amounts.get(key, 0.0)


def _prepare_data(accounts, balance_must_be, company_currency, periods):
	data = []
	for d in accounts:
		amounts = d.get("amounts", {})
		row = {
			"account": d.name,
			"account_name": f"{d.account_number} - {d.account_name}" if d.account_number else d.account_name,
			"parent_account": d.parent_account,
			"is_group": d.is_group,
			"indent": d.indent,
			"currency": company_currency,
		}
		has_value = False
		for p in periods:
			value = flt(amounts.get(p["key"], 0.0), 3)
			if balance_must_be == "Credit":
				# the running total above is (debit - credit); a normal Income
				# balance is credit-heavy, so flip the sign to show it positive.
				value *= -1
			row[p["key"]] = value
			if abs(value) >= get_zero_cutoff(company_currency):
				has_value = True
		row["has_value"] = has_value
		data.append(row)
	return data


def _total_row(label, totals, company_currency, periods):
	row = {
		"account": f"'{label}'",
		"account_name": label,
		"currency": company_currency,
		"is_group": 0,
	}
	for p in periods:
		row[p["key"]] = flt(totals.get(p["key"], 0.0), 3)
	return row


def get_columns(periods):
	columns = [
		{"fieldname": "account", "label": _("Account"), "fieldtype": "Link", "options": "Account", "width": 300},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]
	for p in periods:
		columns.append(
			{
				"fieldname": p["key"],
				"label": p["label"],
				"fieldtype": "Currency",
				"options": "currency",
				"width": 160,
			}
		)
	return columns
