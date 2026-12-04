// Vendor Contract form.
//
// - Item dropdown in "Vendor Contract Items Table" follows Service Type:
//     Material -> stock items only (Maintain Stock = 1)
//     Service  -> non-stock items only (Maintain Stock = 0)
//     Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
//     Assets   -> fixed asset items only (Is Fixed Asset = 1)
//   Re-checked on save in oerp_custom.overrides.vendor_contract.validate_items_for_service_type.
// - Contract Type (fieldname service_type) = Hiring: Cost Center and Total
//   Operational Hours are shown and Reg No is mandatory on item rows (depends_on in the doctype;
//   server re-check: oerp_custom.overrides.vendor_contract.validate_hiring_fields).
// - Submit creates and submits the Blanket Order automatically (server:
//   create_blanket_order_on_submit). Create > Blanket Order shows only when
//   the contract has no active Blanket Order.
// - Cancel: blocked if any linked Blanket Order has a Purchase Order;
//   otherwise the Blanket Orders are cancelled with the contract.
// - material_request: only submitted Material Requests can be picked.
// - Contract Value is read-only: sum of qty * rate, updated live and on save.

// Keep in sync with HIRING_ITEM_GROUP in overrides/vendor_contract.py
const VC_HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";

// ERPNext's item_query only accepts simple operators (=, in, like, ...), not
// "descendants of", so the Hiring group and its sub-groups are loaded once
// and passed as an "in" list.
async function load_hiring_item_groups(frm) {
	if (frm._vc_hiring_groups) return;
	const groups = await frappe.db.get_list("Item Group", {
		filters: [["name", "descendants of (inclusive)", VC_HIRING_ITEM_GROUP]],
		fields: ["name"],
		limit: 500,
	});
	frm._vc_hiring_groups = groups.map((g) => g.name);
}

function vc_item_filters(frm) {
	const service_type = frm.doc.service_type;
	if (service_type === "Material") {
		return { is_stock_item: 1 };
	}
	if (service_type === "Service") {
		return { is_stock_item: 0 };
	}
	if (service_type === "Hiring") {
		return { item_group: ["in", frm._vc_hiring_groups || [VC_HIRING_ITEM_GROUP]] };
	}
	if (service_type === "Assets") {
		return { is_fixed_asset: 1 };
	}
	return {};
}

// Contract Value = sum(qty * rate) of the item rows. Same formula on save in
// oerp_custom.overrides.vendor_contract.set_contract_value.
function set_contract_value(frm) {
	if (frm.doc.docstatus !== 0) return;
	const total = flt(
		(frm.doc.vendor_contract_items_table || []).reduce(
			(sum, row) => sum + flt(row.qty) * flt(row.rate),
			0
		),
		precision("contract_value")
	);
	if (flt(frm.doc.contract_value) !== total) {
		frm.set_value("contract_value", total);
	}
}

frappe.ui.form.on("Vendor Contract Items Table", {
	qty: set_contract_value,
	rate: set_contract_value,
	vendor_contract_items_table_remove: set_contract_value,
});

frappe.ui.form.on("Vendor Contract", {
	setup(frm) {
		frm.set_query("material_request", () => ({ filters: { docstatus: 1 } }));

		// Function form: Service Type is read each time the dropdown opens.
		frm.set_query("item", "vendor_contract_items_table", () => ({
			query: "erpnext.controllers.queries.item_query",
			filters: vc_item_filters(frm),
		}));
	},

	onload(frm) {
		load_hiring_item_groups(frm);
		if (frm.is_new() && !frm.doc.company) {
			frm.set_value("company", frappe.defaults.get_user_default("Company"));
		}
	},

	refresh(frm) {
		const make_bo = () =>
			frappe.model.open_mapped_doc({
				method: "oerp_custom.overrides.vendor_contract.make_blanket_order",
				frm,
			});

		// "+" beside Blanket Order in the Connections area
		frm.make_methods = {
			"Blanket Order": () => {
				if (frm.doc.docstatus !== 1) {
					frappe.throw(__("Submit the Vendor Contract first."));
				}
				make_bo();
			},
		};

		// Cancel goes straight to the server rules (block if POs exist, else
		// cancel the Blanket Orders), not through Frappe's "Cancel All" dialog,
		// which would also offer to cancel the Purchase Orders.
		frm.ignore_doctypes_on_cancel_all = ["Blanket Order", "Purchase Order"];

		// Submit creates the Blanket Order automatically; the button is only a
		// fallback for a contract without an active one.
		if (frm.doc.docstatus === 1) {
			frappe.db
				.count("Blanket Order", {
					filters: { custom_vendor_contract: frm.doc.name, docstatus: ["<", 2] },
				})
				.then((count) => {
					if (!count) {
						frm.add_custom_button(__("Blanket Order"), make_bo, __("Create"));
					}
				});
		}
	},

	service_type(frm) {
		if (frm.doc.service_type === "Hiring") {
			load_hiring_item_groups(frm);
		}
		// Reg No in the item rows turns mandatory/optional with Contract Type.
		frm.refresh_field("vendor_contract_items_table");
		// Rows picked under the old Service Type may no longer fit.
		if ((frm.doc.vendor_contract_items_table || []).some((r) => r.item)) {
			frappe.show_alert({
				message: __("Service Type changed: items that don't match will be blocked on save."),
				indicator: "orange",
			});
		}
	},
});