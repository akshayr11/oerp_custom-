"""Purchase Invoice WHT from its Purchase Order.

The PO carries the Vendor Contract's WHT (custom_wht_applicable / custom_wht_rate, see
po_contract_terms). Before ERPNext works out Tax Withholding on the invoice, each line made from
a PO (directly, or through its Purchase Receipt) gets:

    PO WHT = Yes, rate > 0 -> Apply TDS on, Tax Withholding Category "WHT <rate>%"
                              (created / widened to the invoice's company and posting date)
    PO WHT = No            -> Apply TDS off (the PO says no withholding)

Lines without a PO keep ERPNext's own behaviour (the supplier's / item's category).
"""

import frappe
from frappe.utils import flt


def set_wht_from_purchase_order(doc):
	if doc.get("is_opening") == "Yes" or not doc.get("items"):
		return

	po_by_pr_detail = _po_of_receipt_lines([d.pr_detail for d in doc.items if d.get("pr_detail") and not d.get("purchase_order")])
	terms, categories = {}, {}
	from_po = False

	for item in doc.items:
		po = item.get("purchase_order") or po_by_pr_detail.get(item.get("pr_detail"))
		if not po:
			continue
		if po not in terms:
			terms[po] = frappe.db.get_value("Purchase Order", po, ["custom_wht_applicable", "custom_wht_rate"], as_dict=True) or {}
		wht = terms[po]
		if not wht.get("custom_wht_applicable"):
			continue  # PO without the WHT field filled: ERPNext's default

		from_po = True
		rate = flt(wht.get("custom_wht_rate"))
		if wht.custom_wht_applicable == "Yes" and rate > 0:
			if rate not in categories:
				from oerp_custom.overrides.vendor_contract_wht import get_wht_category

				categories[rate] = get_wht_category(rate, doc.company, doc.posting_date)
			item.apply_tds = 1
			item.tax_withholding_category = categories[rate]
		else:
			item.apply_tds = 0

	if from_po:
		doc.apply_tds = 1 if any(d.get("apply_tds") and d.get("tax_withholding_category") for d in doc.items) else 0


def _po_of_receipt_lines(pr_details):
	if not pr_details:
		return {}
	return dict(
		frappe.get_all(
			"Purchase Receipt Item",
			filters={"name": ("in", list(set(pr_details))), "purchase_order": ("is", "set")},
			fields=["name", "purchase_order"],
			as_list=True,
		)
	)
