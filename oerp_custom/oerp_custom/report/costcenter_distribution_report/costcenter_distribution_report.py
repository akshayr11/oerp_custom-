# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Costcenter Distribution Report.

A dedicated clone of core's own Dimension-wise Accounts Balance Report
(erpnext.accounts.report.dimension_wise_accounts_balance_report), hardcoded
to the Cost Center dimension, with one addition: a parent Cost Center's own
column now shows the SUM of its own GL lines plus every descendant Cost
Center's GL lines, not just its own.

Core's version only rolls up the ACCOUNT tree (a ledger account's value
rolls into its account group) -- it never rolls up the DIMENSION tree, so a
parent Cost Center's column there is always 0 unless something was posted
directly against that parent node. Cost Center is its own NestedSet tree
(is_tree, lft/rgt/parent_cost_center -- confirmed via
erpnext/accounts/doctype/cost_center/cost_center.json), so the same kind of
rollup core already does for Accounts applies here too; this report walks
that tree (get_ancestors_by_cost_center) and attributes each GL line to its
own Cost Center's column AND every ancestor's column.

Row layout (Account tree, indent, has_value/zero-row filtering) and column
shape otherwise follow core's report exactly -- filter_accounts,
filter_out_zero_value_rows, validate_filters and get_zero_cutoff are reused
directly from core rather than reimplemented.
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

	cost_centers = frappe.get_all("Cost Center", filters={"company": filters.company}, pluck="name")
	if not cost_centers:
		return [], []

	columns = get_columns(cost_centers)
	data = get_data(filters, cost_centers)

	return columns, data


def get_data(filters, cost_centers):
	company_currency = erpnext.get_company_currency(filters.company)

	acc = frappe.db.sql(
		"""
		select
			name, account_number, parent_account, lft, rgt, root_type,
			report_type, account_name, include_in_gross, account_type, is_group
		from `tabAccount`
		where company=%s
		order by lft""",
		(filters.company,),
		as_dict=True,
	)
	if not acc:
		return None

	accounts, accounts_by_name, parent_children_map = filter_accounts(acc)

	min_lft, max_rgt = frappe.db.sql(
		"""select min(lft), max(rgt) from `tabAccount` where company=%s""",
		(filters.company,),
	)[0]

	account_names = frappe.db.sql_list(
		"""select name from `tabAccount` where lft >= %s and rgt <= %s and company = %s""",
		(min_lft, max_rgt, filters.company),
	)

	ancestors_by_cost_center = get_ancestors_by_cost_center(filters.company)

	gl_entries_by_account = {}
	set_gl_entries_by_account(filters, account_names, cost_centers, gl_entries_by_account)
	format_gl_entries(gl_entries_by_account, accounts_by_name, ancestors_by_cost_center)
	accumulate_values_into_parents(accounts, accounts_by_name, cost_centers)
	out = prepare_data(accounts, filters, company_currency, cost_centers)
	out = filter_out_zero_value_rows(out, parent_children_map)

	return out


def get_ancestors_by_cost_center(company):
	rows = frappe.db.sql(
		"""select name, lft, rgt from `tabCost Center` where company=%s""",
		(company,),
		as_dict=True,
	)
	return {
		r.name: [
			other.name for other in rows if other.name != r.name and other.lft < r.lft and other.rgt > r.rgt
		]
		for r in rows
	}


def set_gl_entries_by_account(filters, account_names, cost_centers, gl_entries_by_account):
	gl_filters = {
		"company": filters.company,
		"from_date": filters.from_date,
		"to_date": filters.to_date,
		"accounts": tuple(account_names) if account_names else ("",),
		"cost_centers": tuple(cost_centers),
	}

	gl_entries = frappe.db.sql(
		"""
		select posting_date, account, cost_center, debit, credit, is_opening, fiscal_year
		from `tabGL Entry`
		where company=%(company)s
		and account in %(accounts)s
		and cost_center in %(cost_centers)s
		and posting_date >= %(from_date)s
		and posting_date <= %(to_date)s
		and is_cancelled = 0
		order by account, posting_date
		""",
		gl_filters,
		as_dict=True,
	)

	for entry in gl_entries:
		gl_entries_by_account.setdefault(entry.account, []).append(entry)


def format_gl_entries(gl_entries_by_account, accounts_by_name, ancestors_by_cost_center):
	for entries in gl_entries_by_account.values():
		for entry in entries:
			d = accounts_by_name.get(entry.account)
			if not d:
				continue

			cc = entry.get("cost_center")
			if not cc:
				continue

			amount = flt(entry.debit) - flt(entry.credit)
			# the Cost Center's own column, plus every ancestor's column --
			# this is the rollup core's own report never does.
			for target in [cc, *ancestors_by_cost_center.get(cc, [])]:
				fieldname = frappe.scrub(target)
				d[fieldname] = d.get(fieldname, 0.0) + amount


def prepare_data(accounts, filters, company_currency, cost_centers):
	data = []

	for d in accounts:
		has_value = False
		total = 0
		row = {
			"account": d.name,
			"is_group": d.is_group,
			"parent_account": d.parent_account,
			"indent": d.indent,
			"from_date": filters.from_date,
			"to_date": filters.to_date,
			"currency": company_currency,
			"account_name": f"{d.account_number} - {d.account_name}" if d.account_number else d.account_name,
		}

		for cc in cost_centers:
			fieldname = frappe.scrub(cc)
			row[fieldname] = flt(d.get(fieldname, 0.0), 3)

			if abs(row[fieldname]) >= get_zero_cutoff(company_currency):
				has_value = True
				total += row[fieldname]

		row["has_value"] = has_value
		row["total"] = total
		data.append(row)

	return data


def accumulate_values_into_parents(accounts, accounts_by_name, cost_centers):
	"""Accumulate children's values into parent ACCOUNTS -- the ledger
	account hierarchy, unrelated to the Cost Center rollup already baked
	into each value by format_gl_entries above."""
	for d in reversed(accounts):
		if d.parent_account:
			for cc in cost_centers:
				fieldname = frappe.scrub(cc)
				accounts_by_name[d.parent_account][fieldname] = accounts_by_name[d.parent_account].get(
					fieldname, 0.0
				) + d.get(fieldname, 0.0)


def get_columns(cost_centers):
	columns = [
		{"fieldname": "account", "label": _("Account"), "fieldtype": "Link", "options": "Account", "width": 300},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]

	for cc in cost_centers:
		columns.append(
			{
				"fieldname": frappe.scrub(cc),
				"label": cc,
				"fieldtype": "Currency",
				"options": "currency",
				"width": 150,
			}
		)

	columns.append(
		{"fieldname": "total", "label": _("Total"), "fieldtype": "Currency", "options": "currency", "width": 150}
	)

	return columns
