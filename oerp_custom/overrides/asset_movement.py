import frappe
from frappe import _


def validate_hired_asset_contract(doc, method=None):
	"""Hired Asset movements must name a Hiring Contract, and every Asset
	row picked must actually belong to it -- the client's set_query on the
	`asset` field only shapes the dropdown, this is the real check.
	"""
	if not doc.get("custom_is_hired_asset"):
		return

	if not doc.custom_hiring_contract:
		frappe.throw(_("Hiring Contract is mandatory when Hired Asset is checked."))

	for row in doc.assets:
		if not row.asset:
			continue
		asset_contract = frappe.db.get_value("Asset", row.asset, "custom_hiring_contract")
		if asset_contract and asset_contract != doc.custom_hiring_contract:
			frappe.throw(
				_("Row #{0}: Asset {1} belongs to Hiring Contract {2}, not {3}.").format(
					row.idx,
					frappe.bold(row.asset),
					frappe.bold(asset_contract),
					frappe.bold(doc.custom_hiring_contract),
				)
			)
