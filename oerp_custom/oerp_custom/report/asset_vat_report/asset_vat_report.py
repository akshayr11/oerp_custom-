# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Asset VAT Report.

Reproduces a legacy printed report: for every Asset put into service in the
period, its book value, current (depreciated) book value, the GRV
(Purchase Receipt) it was received against and that GRV's own Purchase
Order, the VAT paid on it, and how much of that VAT is attributable to the
asset's life used so far.

VATAmt is the Purchase Receipt Item's own item_tax_amount, for the exact
line the Asset was created against (Asset.purchase_receipt_item). PONo and
GRV Date both come from that same Purchase Receipt (and its own per-line
Purchase Order).

VATAmt Till Used Life = VATAmt x (Used Life / Total Useful Life), straight
line:
  - Used Life is the asset's In Service Date (available_for_use_date) up to
    the report's own To Date filter, in years (days / 365) -- not rounded,
    so a sub-year-old asset still amortizes a small, non-zero slice of its
    VAT rather than none at all.
  - Total Useful Life is the asset's own depreciation schedule: Total
    Number of Depreciations x Frequency of Depreciation (months) / 12. An
    asset with no depreciation schedule configured has nothing to amortize
    against, so its VATAmt Till Used Life is 0.
VATLiability is simply the remainder: VATAmt - VATAmt Till Used Life.

Rows are grouped by Asset Category (the legacy report's "Asset Grp"), each
with its own subtotal, plus a Grand Total -- same convention as this app's
other grouped reports (e.g. Cost Center Client PO Mapping Report).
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
		"a.docstatus = 1",
		"a.company = %(company)s",
		"a.available_for_use_date between %(from_date)s and %(to_date)s",
	]
	values = {"company": filters.company, "from_date": filters.from_date, "to_date": filters.to_date}

	if filters.get("asset_category"):
		conditions.append("a.asset_category = %(asset_category)s")
		values["asset_category"] = filters.asset_category

	condition_str = " and ".join(conditions)

	assets = frappe.db.sql(
		f"""
		select
			a.name as asset_no,
			a.asset_category,
			a.asset_name,
			a.available_for_use_date,
			a.purchase_amount,
			a.value_after_depreciation,
			a.purchase_receipt,
			a.purchase_receipt_item,
			a.total_number_of_depreciations,
			a.frequency_of_depreciation
		from `tabAsset` a
		where {condition_str}
		order by a.asset_category, a.name
		""",
		values,
		as_dict=True,
	)
	if not assets:
		return []

	pr_names = list({a.purchase_receipt for a in assets if a.purchase_receipt})
	grv_dates = {}
	if pr_names:
		for r in frappe.get_all(
			"Purchase Receipt", filters={"name": ["in", pr_names]}, fields=["name", "posting_date"]
		):
			grv_dates[r.name] = r.posting_date

	pr_item_names = list({a.purchase_receipt_item for a in assets if a.purchase_receipt_item})
	pr_items = {}
	if pr_item_names:
		for r in frappe.get_all(
			"Purchase Receipt Item",
			filters={"name": ["in", pr_item_names]},
			fields=["name", "item_tax_amount", "purchase_order"],
		):
			pr_items[r.name] = r

	to_date = getdate(filters.to_date)

	data = []
	current_group = None
	group_totals = None
	grand_totals = _new_totals()

	def flush_group():
		if group_totals:
			data.append(_total_row(_("Total for {0}").format(current_group), group_totals))
			data.append({})

	for a in assets:
		group_label = a.asset_category or _("(No Asset Category)")
		if group_label != current_group:
			flush_group()
			data.append({"asset_grp": group_label})
			current_group = group_label
			group_totals = _new_totals()

		pr_item = pr_items.get(a.purchase_receipt_item) or frappe._dict()
		vat_amt = flt(pr_item.get("item_tax_amount"))

		useful_life_years = flt(a.total_number_of_depreciations) * flt(a.frequency_of_depreciation) / 12
		used_life_years = 0.0
		if a.available_for_use_date:
			days_used = (to_date - getdate(a.available_for_use_date)).days
			used_life_years = max(0.0, days_used / 365.0)

		vat_till_used_life = flt(vat_amt * used_life_years / useful_life_years, 3) if useful_life_years else 0.0
		vat_liability = flt(vat_amt - vat_till_used_life, 3)

		row = {
			"asset_grp": "",
			"asset_no": a.asset_no,
			"asset_desc": a.asset_name,
			"in_service_date": a.available_for_use_date,
			"book_value": flt(a.purchase_amount, 3),
			"cur_bk_value": flt(a.value_after_depreciation, 3),
			"grv_date": grv_dates.get(a.purchase_receipt),
			"po_no": pr_item.get("purchase_order"),
			"vat_amt": flt(vat_amt, 3),
			"used_life_yrs": int(used_life_years),
			"vat_amt_till_used_life": vat_till_used_life,
			"vat_liability": vat_liability,
		}
		data.append(row)

		for totals in (group_totals, grand_totals):
			totals["book_value"] += row["book_value"]
			totals["cur_bk_value"] += row["cur_bk_value"]
			totals["vat_amt"] += row["vat_amt"]
			totals["vat_amt_till_used_life"] += row["vat_amt_till_used_life"]
			totals["vat_liability"] += row["vat_liability"]

	flush_group()
	data.append(_total_row(_("Grand Total"), grand_totals))

	return data


def _new_totals():
	return {"book_value": 0.0, "cur_bk_value": 0.0, "vat_amt": 0.0, "vat_amt_till_used_life": 0.0, "vat_liability": 0.0}


def _total_row(label, totals):
	return {
		"asset_grp": "",
		"asset_desc": label,
		"book_value": flt(totals["book_value"], 3),
		"cur_bk_value": flt(totals["cur_bk_value"], 3),
		"vat_amt": flt(totals["vat_amt"], 3),
		"vat_amt_till_used_life": flt(totals["vat_amt_till_used_life"], 3),
		"vat_liability": flt(totals["vat_liability"], 3),
	}


def get_columns():
	return [
		{"label": _("Asset Grp"), "fieldname": "asset_grp", "fieldtype": "Data", "width": 90},
		{"label": _("Asset No"), "fieldname": "asset_no", "fieldtype": "Link", "options": "Asset", "width": 120},
		{"label": _("Asset Desc"), "fieldname": "asset_desc", "fieldtype": "Data", "width": 180},
		{"label": _("InService Date"), "fieldname": "in_service_date", "fieldtype": "Date", "width": 110},
		{"label": _("Book value"), "fieldname": "book_value", "fieldtype": "Currency", "width": 110},
		{"label": _("CurBkValue"), "fieldname": "cur_bk_value", "fieldtype": "Currency", "width": 110},
		{"label": _("GRV Date"), "fieldname": "grv_date", "fieldtype": "Date", "width": 100},
		{"label": _("PONo"), "fieldname": "po_no", "fieldtype": "Link", "options": "Purchase Order", "width": 120},
		{"label": _("VATAmt"), "fieldname": "vat_amt", "fieldtype": "Currency", "width": 100},
		{"label": _("Used Life (Yrs)"), "fieldname": "used_life_yrs", "fieldtype": "Int", "width": 100},
		{
			"label": _("VATAmt Till Used Life"),
			"fieldname": "vat_amt_till_used_life",
			"fieldtype": "Currency",
			"width": 150,
		},
		{"label": _("VATLiability"), "fieldname": "vat_liability", "fieldtype": "Currency", "width": 110},
	]


def get_message(filters):
	from_date = formatdate(filters.from_date, "dd/MM/yyyy") if filters.get("from_date") else ""
	to_date = formatdate(filters.to_date, "dd/MM/yyyy") if filters.get("to_date") else ""

	return f"""
		<div style="text-align:center; font-weight:bold; font-size: 14px; margin-bottom:8px;">
			ASSET VAT REPORT
		</div>
		<div style="display:flex; justify-content:space-between; border-top:1px solid #d1d8dd; border-bottom:1px solid #d1d8dd; padding:4px 0;">
			<span>FROM DATE: {from_date}</span>
			<span>TO DATE: {to_date}</span>
		</div>
	"""
