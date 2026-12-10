// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

// "Approved" = Submitted (docstatus 1) -- same plain Draft/Submitted model
// as Vendor Contract, no separate workflow. oerp_custom.overrides
// .sales_contract.make_sales_invoice also re-checks this server-side.

frappe.ui.form.on("Sales Contract", {
	refresh(frm) {
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("Sales Invoice"), () => {
				frappe.model.open_mapped_doc({
					method: "oerp_custom.overrides.sales_contract.make_sales_invoice",
					frm: frm,
				});
			}, __("Create"));
		}
	},
});

// Contract Value = sum(Qty x Rate) across the items table -- set here just
// for a live preview while editing; the server (sales_contract.py validate)
// is what actually computes and persists it.
frappe.ui.form.on("Sales Contract Items Table", {
	qty: (frm) => set_contract_value(frm),
	rate: (frm) => set_contract_value(frm),
	sales_contract_items_table_remove: (frm) => set_contract_value(frm),
});

function set_contract_value(frm) {
	const total = (frm.doc.sales_contract_items_table || []).reduce(
		(sum, row) => sum + flt(row.qty) * flt(row.rate),
		0
	);
	frm.set_value("contract_value", total);
}
