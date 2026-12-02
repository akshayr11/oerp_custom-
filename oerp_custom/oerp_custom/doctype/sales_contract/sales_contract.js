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
