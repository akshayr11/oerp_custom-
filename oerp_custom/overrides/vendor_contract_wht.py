"""Vendor Contract WHT -> Supplier's Tax Withholding Category.

When a Vendor Contract with WHT Applicable = Yes is submitted, the category for its WHT Rate
("WHT 5%") is found or created, made to cover the contract's company and period, and set on the
contract's supplier.
"""

import frappe
from frappe import _
from frappe.utils import add_years, flt, get_year_ending, getdate, nowdate

WHT_ACCOUNT_NAMES = ("%Withholding%", "%WHT%", "%TDS%")


def set_supplier_wht(doc):
	if doc.get("wht_applicable") != "Yes" or flt(doc.get("wht_rate")) <= 0 or not doc.get("vendor"):
		return

	category = get_wht_category(flt(doc.wht_rate), doc.company, doc.get("contract_start_date"), doc.get("contract_end_date"))
	if frappe.db.get_value("Supplier", doc.vendor, "tax_withholding_category") != category:
		frappe.db.set_value("Supplier", doc.vendor, "tax_withholding_category", category)
		frappe.msgprint(
			_("Tax Withholding Category {0} set on Supplier {1}.").format(frappe.bold(category), frappe.bold(doc.vendor)),
			alert=True,
		)


def category_name(rate):
	return "WHT {0}%".format(("%.4f" % rate).rstrip("0").rstrip("."))


def get_wht_category(rate, company, start_date=None, end_date=None):
	"""The category for this rate, covering company and the start..end period."""
	name = category_name(rate)
	from_date = getdate(start_date or nowdate())
	to_date = getdate(end_date) if end_date else getdate(get_year_ending(from_date))
	if to_date <= from_date:  # core needs From Date strictly before To Date
		to_date = getdate(get_year_ending(from_date))
		if to_date <= from_date:
			to_date = getdate(add_years(from_date, 1))

	if frappe.db.exists("Tax Withholding Category", name):
		cat = frappe.get_doc("Tax Withholding Category", name)
	else:
		cat = frappe.new_doc("Tax Withholding Category")
		cat.name = name
		cat.category_name = name

	changed = cat.is_new()

	# one row for the rate, widened to cover every contract period using it
	row = next((r for r in cat.rates if not r.tax_withholding_group and flt(r.tax_withholding_rate) == rate), None)
	if not row:
		cat.append("rates", {"tax_withholding_rate": rate, "from_date": from_date, "to_date": to_date})
		changed = True
	else:
		if getdate(row.from_date) > from_date:
			row.from_date, changed = from_date, True
		if getdate(row.to_date) < to_date:
			row.to_date, changed = to_date, True

	if company and not any(a.company == company for a in cat.accounts):
		cat.append("accounts", {"company": company, "account": get_wht_account(company)})
		changed = True

	if changed:
		cat.flags.ignore_permissions = True
		cat.save() if not cat.is_new() else cat.insert()
	return cat.name


def get_wht_account(company):
	"""The company's withholding account: one already used by a category, else found by name."""
	account = frappe.db.get_value("Tax Withholding Account", {"company": company, "parenttype": "Tax Withholding Category"}, "account")
	if account:
		return account
	for pattern in WHT_ACCOUNT_NAMES:
		account = frappe.db.get_value(
			"Account",
			{"company": company, "is_group": 0, "disabled": 0, "account_name": ["like", pattern]},
			"name",
			order_by="name",
		)
		if account:
			return account
	frappe.throw(
		_("No Tax Withholding account found for {0}. Create a ledger account named 'Tax Withholding' under Duties and Taxes, then submit again.").format(frappe.bold(company)),
		title=_("WHT Account Missing"),
	)
