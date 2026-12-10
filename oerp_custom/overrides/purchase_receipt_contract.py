# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Purchase Receipt: Vendor Contract number from the Purchase Order.

Fills the Purchase Receipt header field custom_vendor_contract on save when
it is empty, from the PO rows the receipt was made from:

    1. a PO row from a Blanket Order -> that Blanket Order's custom_vendor_contract
    2. otherwise                     -> the PO row's own custom_vendor_contract

If the receipt covers more than one contract, the first is used and the user
is told which others were found. A value typed in by hand is kept.

Kept apart from overrides/purchase_receipt.py (sync_net_amount_display).
"""

import frappe
from frappe import _

PR_CONTRACT_FIELD = "custom_vendor_contract"


def set_vendor_contract_from_po(doc, method=None):
	if doc.get(PR_CONTRACT_FIELD):
		return

	po_item_names = [r.purchase_order_item for r in doc.get("items") or [] if r.get("purchase_order_item")]
	if not po_item_names:
		return

	po_rows = frappe.get_all(
		"Purchase Order Item",
		filters={"name": ["in", po_item_names]},
		fields=["name", "blanket_order", "custom_vendor_contract"],
	)

	blanket_orders = list({r.blanket_order for r in po_rows if r.blanket_order})
	contract_by_bo = {}
	if blanket_orders:
		contract_by_bo = {
			b.name: b.custom_vendor_contract
			for b in frappe.get_all(
				"Blanket Order",
				filters={"name": ["in", blanket_orders]},
				fields=["name", "custom_vendor_contract"],
			)
		}

	# Keep the receipt's row order, so "first" means the first row.
	row_by_name = {r.name: r for r in po_rows}
	contracts = []
	for name in po_item_names:
		row = row_by_name.get(name)
		if not row:
			continue
		contract = contract_by_bo.get(row.blanket_order) or row.custom_vendor_contract
		if contract and contract not in contracts:
			contracts.append(contract)

	if not contracts:
		return

	doc.set(PR_CONTRACT_FIELD, contracts[0])
	if len(contracts) > 1:
		frappe.msgprint(
			_("This receipt covers several Vendor Contracts ({0}). {1} was set; change it if needed.").format(
				", ".join(contracts), frappe.bold(contracts[0])
			),
			indicator="orange",
			alert=True,
		)