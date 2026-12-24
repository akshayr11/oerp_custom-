// Sales Invoice: fields carried over from an approved (submitted) Sales
// Contract -- see oerp_custom.overrides.sales_contract.make_sales_invoice.
//
// custom_sales_contract_number only ever offers contracts belonging to the
// selected Customer (docstatus 1 = approved -- no separate workflow).
// oerp_custom.overrides.sales_contract.validate_contract_customer_match
// re-checks this same rule on validate -- this filter only shapes the
// dropdown.
//
// "Get Items From > Sales Contract" sits in core's own button group
// (erpnext/accounts/doctype/sales_invoice/sales_invoice.js
// toggle_get_items), alongside Sales Order/Quotation/Timesheet/Delivery
// Note -- its removal list is hardcoded to those four labels, so
// "Sales Contract" is never touched by core's own refresh.

frappe.ui.form.on("Sales Invoice", {
	setup(frm) {
		set_sales_contract_filter(frm);
	},

	refresh(frm) {
		set_sales_contract_filter(frm);
		add_get_items_from_sales_contract(frm);
		lock_contract_rates(frm);
	},

	customer(frm) {
		set_sales_contract_filter(frm);
	},

	custom_sales_contract_number(frm) {
		lock_contract_rates(frm);
	},
});

// Invoiced against a Sales Contract: only the Qty can change. The rate and everything that changes
// it (price list rate, discount, margin, UOM) stay the contract's; the server sets them back too.
const CONTRACT_LOCKED_FIELDS = [
	"rate",
	"price_list_rate",
	"discount_percentage",
	"discount_amount",
	"margin_type",
	"margin_rate_or_amount",
	"uom",
];

function lock_contract_rates(frm) {
	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
	if (!grid) return;
	const locked = frm.doc.custom_sales_contract_number ? 1 : 0;
	CONTRACT_LOCKED_FIELDS.forEach((fieldname) => {
		if (grid.docfields.some((df) => df.fieldname === fieldname)) {
			grid.update_docfield_property(fieldname, "read_only", locked);
		}
	});
}

function set_sales_contract_filter(frm) {
	frm.set_query("custom_sales_contract_number", () => ({
		filters: {
			customer: frm.doc.customer || "",
			company: frm.doc.company || "",
			docstatus: 1,
		},
	}));
}

function add_get_items_from_sales_contract(frm) {
	if (frm.doc.docstatus !== 0) {
		return;
	}

	frm.add_custom_button(__("Sales Contract"), () => {
		erpnext.utils.map_current_doc({
			method: "oerp_custom.overrides.sales_contract.make_sales_invoice",
			source_doctype: "Sales Contract",
			target: frm,
			setters: [
				{
					fieldtype: "Link",
					label: __("Customer"),
					options: "Customer",
					fieldname: "customer",
					default: frm.doc.customer,
				},
			],
			get_query_filters: { docstatus: 1, company: frm.doc.company },
			allow_child_item_selection: true,
			child_fieldname: "sales_contract_items_table",
			child_columns: ["item", "item_name", "qty", "sub_uom", "rate"],
		});
	}, __("Get Items From"));
}
