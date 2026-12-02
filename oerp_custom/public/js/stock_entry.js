// Stock Entry: the Client PO field only ever offers Client POs that belong
// to the selected Cost Center. oerp_custom.overrides.stock_entry
// .validate_client_po_cost_center re-checks this same rule on validate --
// this filter only shapes the dropdown.

frappe.ui.form.on("Stock Entry", {
	setup(frm) {
		set_client_po_filter(frm);
	},

	refresh(frm) {
		set_client_po_filter(frm);
	},

	cost_center(frm) {
		set_client_po_filter(frm);
		if (frm.doc.custom_client_po) {
			frm.set_value("custom_client_po", null);
		}
	},
});

function set_client_po_filter(frm) {
	frm.set_query("custom_client_po", () => ({
		filters: { cost_center: frm.doc.cost_center || "" },
	}));
}
