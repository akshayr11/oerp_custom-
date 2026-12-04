// Material Request: contract type checkboxes, item filter, Create > Vendor Contract.
//
// Loaded IN ADDITION to public/js/material_request.js (hooks.py doctype_js
// lists both), so nothing in that file is replaced.
//
// - custom_by_material_ / custom_by_service_ / custom_by_hiring_: ticking one
//   unticks the other two. Server re-check:
//   oerp_custom.overrides.material_request_contract.validate_mr_contract_type
// - Item dropdown:
//     By Material -> stock items only (Maintain Stock = 1)
//     By Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
//     otherwise   -> whatever query was already set (ERPNext / material_request.js)
// - Submitted MR: Create > Vendor Contract.

// Keep in sync with MR_TYPE_FIELDS in overrides/material_request_contract.py
const MR_TYPE_FIELDS = {
	custom_by_material_: "Material",
	custom_by_service_: "Service",
	custom_by_hiring_: "Hiring",
};
// Keep in sync with HIRING_ITEM_GROUP in overrides/vendor_contract.py
const MR_HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";

function mr_contract_type(doc) {
	for (const [fieldname, type] of Object.entries(MR_TYPE_FIELDS)) {
		if (doc[fieldname]) return type;
	}
	return null;
}

// ERPNext's item_query only takes simple operators, so the Hiring group and
// its sub-groups are loaded once and passed as an "in" list.
async function mr_load_hiring_groups(frm) {
	if (frm._mr_hiring_groups) return;
	const groups = await frappe.db.get_list("Item Group", {
		filters: [["name", "descendants of (inclusive)", MR_HIRING_ITEM_GROUP]],
		fields: ["name"],
		limit: 500,
	});
	frm._mr_hiring_groups = groups.map((g) => g.name);
}

// Wrap whatever item_code query is already set: Material / Hiring get ours,
// everything else falls through to the original.
function mr_wrap_item_query(frm) {
	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
	const field = grid && grid.get_field("item_code");
	if (!field || field.get_query === field._mr_contract_query) return;

	const original = field.get_query;
	field._mr_contract_query = function (doc, cdt, cdn) {
		const type = mr_contract_type(doc);
		const purchase = doc.material_request_type === "Purchase" ? { is_purchase_item: 1 } : {};

		if (type === "Material") {
			return {
				query: "erpnext.controllers.queries.item_query",
				filters: { is_stock_item: 1, ...purchase },
			};
		}
		if (type === "Hiring") {
			return {
				query: "erpnext.controllers.queries.item_query",
				filters: { item_group: ["in", frm._mr_hiring_groups || [MR_HIRING_ITEM_GROUP]], ...purchase },
			};
		}
		return typeof original === "function" ? original.apply(this, arguments) : original || {};
	};
	field.get_query = field._mr_contract_query;
}

function mr_toggle_type(frm, checked_field) {
	if (!frm.doc[checked_field]) return;

	Object.keys(MR_TYPE_FIELDS).forEach((fieldname) => {
		if (fieldname !== checked_field && frm.doc[fieldname]) {
			frm.set_value(fieldname, 0);
		}
	});

	if (MR_TYPE_FIELDS[checked_field] === "Hiring") {
		mr_load_hiring_groups(frm);
	}
	if ((frm.doc.items || []).some((r) => r.item_code)) {
		frappe.show_alert({
			message: __("Type changed: items that don't match will be blocked on save."),
			indicator: "orange",
		});
	}
}

frappe.ui.form.on("Material Request", {
	onload(frm) {
		mr_load_hiring_groups(frm);
	},

	refresh(frm) {
		mr_wrap_item_query(frm);

		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(
				__("Vendor Contract"),
				() =>
					frappe.model.open_mapped_doc({
						method: "oerp_custom.overrides.material_request_contract.make_vendor_contract",
						frm,
					}),
				__("Create")
			);
		}
	},

	custom_by_material_(frm) {
		mr_toggle_type(frm, "custom_by_material_");
	},

	custom_by_service_(frm) {
		mr_toggle_type(frm, "custom_by_service_");
	},

	custom_by_hiring_(frm) {
		mr_toggle_type(frm, "custom_by_hiring_");
	},
});