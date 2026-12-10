import frappe
from frappe import _


@frappe.whitelist()
def hired_equipment_query(doctype, txt, searchfield, start, page_len, filters):
	"""Equipment Link query for Asset Movement's custom_hired_items child table --
	restricts the dropdown to only equipment that's actually on the selected Hiring
	Contract (the real check still lives server-side in validate_hired_asset_contract
	below; this just shapes what's offered)."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	contract = filters.get("hiring_contract")
	if not contract:
		return []
	return frappe.get_all(
		"Hiring Contract Item",
		filters={"parent": contract, "equipment": ("like", f"%{txt}%")},
		fields=["equipment"],
		distinct=True,
		as_list=True,
	)


@frappe.whitelist()
def get_contract_equipment_units(hiring_contract):
	"""Equipment -> list of Vehicle Reg. No. on this Hiring Contract, for
	auto-filling vehicle_number on Asset Movement's custom_hired_items when
	an equipment resolves to exactly one unit."""
	rows = frappe.get_all(
		"Hiring Contract Item",
		filters={"parent": hiring_contract},
		fields=["equipment", "equipment_name", "vehicle_number"],
	)
	out = {}
	for row in rows:
		out.setdefault(row.equipment, []).append(row)
	return out


def validate_hired_asset_contract(doc, method=None):
	"""Hired equipment is never registered in the system as an Asset, so it
	can't go in the core `assets` table (Asset Movement Item.asset is a
	mandatory Link to Asset) -- hired rows live in `custom_hired_items`
	instead, sourced from the selected Hiring Contract's own item rows
	(equipment + vehicle reg. no.). Core's `assets.reqd` is relaxed to 0 via
	property setter so a purely-hired movement can still save; this function
	enforces the equivalent "at least one row" rule for whichever table
	actually applies, and re-checks that every hired row genuinely belongs
	to the selected contract -- the client's filtering when building the
	table only shapes what gets offered, this is the real check.
	"""
	if doc.get("custom_is_hired_asset"):
		if not doc.custom_hiring_contract:
			frappe.throw(_("Hiring Contract is mandatory when Hired Asset is checked."))

		if not doc.get("custom_hired_items"):
			frappe.throw(_("Please add at least one item to the Hired Items table."))

		contract_items = frappe.get_all(
			"Hiring Contract Item",
			filters={"parent": doc.custom_hiring_contract},
			fields=["equipment", "vehicle_number"],
		)
		valid_pairs = {(d.equipment, d.vehicle_number) for d in contract_items}

		for row in doc.custom_hired_items:
			if (row.equipment, row.vehicle_number) not in valid_pairs:
				frappe.throw(
					_("Row #{0}: {1} ({2}) is not an item on Hiring Contract {3}.").format(
						row.idx,
						frappe.bold(row.equipment_name or row.equipment),
						frappe.bold(row.vehicle_number or ""),
						frappe.bold(doc.custom_hiring_contract),
					)
				)
	else:
		if not doc.get("assets"):
			frappe.throw(_("Please add at least one Asset."))
