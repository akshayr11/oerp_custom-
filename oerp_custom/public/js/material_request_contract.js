// // ===========================================================================
// // Contract type checkboxes + item filter + Create > Vendor Contract
// // Paste at the END of public/js/material_request.js.
// // Wrapped in an IIFE so its names can't clash with the code above.
// //
// // - By Material / By Service / By Hiring / By Assets: ticking one unticks the others.
// // - Item dropdown:
// //     By Material -> stock items only (Maintain Stock = 1)
// //     By Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
// //     By Assets   -> fixed asset items only (Is Fixed Asset = 1)
// //     By Service / none -> no extra filter (service rule stays in service_naming.py)
// // - Submitted MR: Create > Vendor Contract.
// // Server re-check: oerp_custom.overrides.material_request_contract.validate_mr_contract_type
// // ===========================================================================
// (() => {
// 	// Keep in sync with MR_TYPE_FIELDS in overrides/material_request_contract.py
// 	const TYPE_FIELDS = {
// 		custom_by_material_: "Material",
// 		custom_by_service_: "Service",
// 		custom_by_hiring_: "Hiring",
// 		custom_by_assets_: "Assets",
// 	};
// 	// Keep in sync with HIRING_ITEM_GROUP in overrides/vendor_contract.py
// 	const HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";
//
// 	function contract_type(doc) {
// 		for (const [fieldname, type] of Object.entries(TYPE_FIELDS)) {
// 			if (doc[fieldname]) return type;
// 		}
// 		return null;
// 	}
//
// 	// ERPNext's item_query only takes simple operators, so the Hiring group
// 	// and its sub-groups are loaded once and passed as an "in" list.
// 	async function load_hiring_groups(frm) {
// 		if (frm._mrc_hiring_groups) return;
// 		const groups = await frappe.db.get_list("Item Group", {
// 			filters: [["name", "descendants of (inclusive)", HIRING_ITEM_GROUP]],
// 			fields: ["name"],
// 			limit: 500,
// 		});
// 		frm._mrc_hiring_groups = groups.map((g) => g.name);
// 	}
//
// 	function set_item_query(frm) {
// 		frm.set_query("item_code", "items", (doc) => {
// 			const filters = doc.material_request_type === "Purchase" ? { is_purchase_item: 1 } : {};
// 			const type = contract_type(doc);
//
// 			if (type === "Material") {
// 				filters.is_stock_item = 1;
// 			} else if (type === "Hiring") {
// 				filters.item_group = ["in", frm._mrc_hiring_groups || [HIRING_ITEM_GROUP]];
// 			} else if (type === "Assets") {
// 				filters.is_fixed_asset = 1;
// 			}
// 			// Service / none: no contract filter.
// 			return { query: "erpnext.controllers.queries.item_query", filters };
// 		});
// 	}
//
// 	function toggle_type(frm, checked_field) {
// 		if (!frm.doc[checked_field]) return;
//
// 		Object.keys(TYPE_FIELDS).forEach((fieldname) => {
// 			if (fieldname !== checked_field && frm.doc[fieldname]) {
// 				frm.set_value(fieldname, 0);
// 			}
// 		});
//
// 		if (TYPE_FIELDS[checked_field] === "Hiring") {
// 			load_hiring_groups(frm);
// 		}
// 		if (TYPE_FIELDS[checked_field] !== "Service" && (frm.doc.items || []).some((r) => r.item_code)) {
// 			frappe.show_alert({
// 				message: __("Type changed: items that don't match will be blocked on save."),
// 				indicator: "orange",
// 			});
// 		}
// 	}
//
// 	frappe.ui.form.on("Material Request", {
// 		onload(frm) {
// 			load_hiring_groups(frm);
// 		},
//
// 		refresh(frm) {
// 			// On refresh, after ERPNext's own item query, so this one wins.
// 			set_item_query(frm);
//
// 			if (frm.doc.docstatus === 1) {
// 				frm.add_custom_button(
// 					__("Vendor Contract"),
// 					() =>
// 						frappe.model.open_mapped_doc({
// 							method: "oerp_custom.overrides.material_request_contract.make_vendor_contract",
// 							frm,
// 						}),
// 					__("Create")
// 				);
// 			}
// 		},
//
// 		custom_by_material_(frm) {
// 			toggle_type(frm, "custom_by_material_");
// 		},
//
// 		custom_by_service_(frm) {
// 			toggle_type(frm, "custom_by_service_");
// 		},
//
// 		custom_by_hiring_(frm) {
// 			toggle_type(frm, "custom_by_hiring_");
// 		},
//
// 		custom_by_assets_(frm) {
// 			toggle_type(frm, "custom_by_assets_");
// 		},
// 	});
// })();

// ===========================================================================
// Contract type checkboxes + item filter + Create > Vendor Contract
// Paste at the END of public/js/material_request.js.
// Wrapped in an IIFE so its names can't clash with the code above.
//
// - By Material / By Service / By Hiring / By Assets: ticking one unticks the others.
// - Item dropdown:
//     By Material -> stock items only (Maintain Stock = 1)
//     By Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
//     By Assets   -> fixed asset items only (Is Fixed Asset = 1)
//     By Service / none -> no extra filter (service rule stays in service_naming.py)
// - Submitted MR: Create > Vendor Contract.
// Server re-check: oerp_custom.overrides.material_request_contract.validate_mr_contract_type
// ===========================================================================
(() => {
	// Keep in sync with MR_TYPE_FIELDS in overrides/material_request_contract.py
	const TYPE_FIELDS = {
		custom_by_material_: "Material",
		custom_by_service_: "Service",
		custom_by_hiring_: "Hiring",
		custom_by_assets_: "Assets",
	};
	// Keep in sync with HIRING_ITEM_GROUP in overrides/vendor_contract.py
	const HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";

	function contract_type(doc) {
		for (const [fieldname, type] of Object.entries(TYPE_FIELDS)) {
			if (doc[fieldname]) return type;
		}
		return null;
	}

	// ERPNext's item_query only takes simple operators, so the Hiring group
	// and its sub-groups are loaded once and passed as an "in" list.
	async function load_hiring_groups(frm) {
		if (frm._mrc_hiring_groups) return;
		const groups = await frappe.db.get_list("Item Group", {
			filters: [["name", "descendants of (inclusive)", HIRING_ITEM_GROUP]],
			fields: ["name"],
			limit: 500,
		});
		frm._mrc_hiring_groups = groups.map((g) => g.name);
	}

	function set_item_query(frm) {
		frm.set_query("item_code", "items", (doc) => {
			const filters = doc.material_request_type === "Purchase" ? { is_purchase_item: 1 } : {};
			const type = contract_type(doc);

			if (type === "Material") {
				filters.is_stock_item = 1;
			} else if (type === "Hiring") {
				filters.item_group = ["in", frm._mrc_hiring_groups || [HIRING_ITEM_GROUP]];
			} else if (type === "Assets") {
				filters.is_fixed_asset = 1;
			}
			// Service / none: no contract filter.
			return { query: "erpnext.controllers.queries.item_query", filters };
		});
	}

	function toggle_type(frm, checked_field) {
		if (!frm.doc[checked_field]) return;

		Object.keys(TYPE_FIELDS).forEach((fieldname) => {
			if (fieldname !== checked_field && frm.doc[fieldname]) {
				frm.set_value(fieldname, 0);
			}
		});

		if (TYPE_FIELDS[checked_field] === "Hiring") {
			load_hiring_groups(frm);
		}
		if (TYPE_FIELDS[checked_field] !== "Service" && (frm.doc.items || []).some((r) => r.item_code)) {
			frappe.show_alert({
				message: __("Type changed: items that don't match will be blocked on save."),
				indicator: "orange",
			});
		}
	}

	frappe.ui.form.on("Material Request", {
		onload(frm) {
			load_hiring_groups(frm);
		},

		refresh(frm) {
			// On refresh, after ERPNext's own item query, so this one wins.
			set_item_query(frm);

			if (frm.doc.docstatus === 1 && !frm.doc.custom_is_contract_variation) {
				frm.add_custom_button(
					__("Vendor Contract"),
					() =>
						frappe.model.open_mapped_doc({
							method: "oerp_custom.overrides.material_request_contract.make_vendor_contract",
							frm,
						}),
					__("Create")
				);
				const name = frm.doc.name;
				frappe.call({
					method: "oerp_custom.doctype_functions.vendor_sq_comparison.has_comparison",
					args: { material_request: name }
				}).then(({message}) => {
					if (message && frm.doc.name === name) {
						frm.remove_custom_button(__("Vendor Contract"), __("Create"));
						frm.remove_custom_button(__("Purchase Order"), __("Create"));
					}
				});
			}
		},

		custom_by_material_(frm) {
			toggle_type(frm, "custom_by_material_");
		},

		custom_by_service_(frm) {
			toggle_type(frm, "custom_by_service_");
		},

		custom_by_hiring_(frm) {
			toggle_type(frm, "custom_by_hiring_");
		},

		custom_by_assets_(frm) {
			toggle_type(frm, "custom_by_assets_");
		},
	});
})();