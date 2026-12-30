// // // Vendor Contract form.
// // //
// // // - Item dropdown in "Vendor Contract Items Table" follows Service Type:
// // //     Material -> stock items only (Maintain Stock = 1)
// // //     Service  -> non-stock items only (Maintain Stock = 0)
// // //     Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
// // //     Assets   -> fixed asset items only (Is Fixed Asset = 1)
// // //   Re-checked on save in oerp_custom.overrides.vendor_contract.validate_items_for_service_type.
// // // - Contract Type (fieldname service_type) = Hiring: Cost Center and Total
// // //   Operational Hours are shown and Reg No is mandatory on item rows (depends_on in the doctype;
// // //   server re-check: oerp_custom.overrides.vendor_contract.validate_hiring_fields).
// // // - Submit creates and submits the Blanket Order automatically (server:
// // //   create_blanket_order_on_submit). Create > Blanket Order shows only when
// // //   the contract has no active Blanket Order.
// // // - Cancel: blocked if any linked Blanket Order has a Purchase Order;
// // //   otherwise the Blanket Orders are cancelled with the contract.
// // // - material_request: only submitted Material Requests can be picked.
// // // - Contract Value is read-only: sum of qty * rate, updated live and on save.
// //
// // // Keep in sync with HIRING_ITEM_GROUP in overrides/vendor_contract.py
// // const VC_HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";
// //
// // // ERPNext's item_query only accepts simple operators (=, in, like, ...), not
// // // "descendants of", so the Hiring group and its sub-groups are loaded once
// // // and passed as an "in" list.
// // async function load_hiring_item_groups(frm) {
// // 	if (frm._vc_hiring_groups) return;
// // 	const groups = await frappe.db.get_list("Item Group", {
// // 		filters: [["name", "descendants of (inclusive)", VC_HIRING_ITEM_GROUP]],
// // 		fields: ["name"],
// // 		limit: 500,
// // 	});
// // 	frm._vc_hiring_groups = groups.map((g) => g.name);
// // }
// //
// // function vc_item_filters(frm) {
// // 	const service_type = frm.doc.service_type;
// // 	if (service_type === "Material") {
// // 		return { is_stock_item: 1 };
// // 	}
// // 	if (service_type === "Service") {
// // 		return { is_stock_item: 0 };
// // 	}
// // 	if (service_type === "Hiring") {
// // 		return { item_group: ["in", frm._vc_hiring_groups || [VC_HIRING_ITEM_GROUP]] };
// // 	}
// // 	if (service_type === "Assets") {
// // 		return { is_fixed_asset: 1 };
// // 	}
// // 	return {};
// // }
// //
// // // Contract Value = sum(qty * rate) of the item rows. Same formula on save in
// // // oerp_custom.overrides.vendor_contract.set_contract_value.
// // function set_contract_value(frm) {
// // 	if (frm.doc.docstatus !== 0) return;
// // 	const total = flt(
// // 		(frm.doc.vendor_contract_items_table || []).reduce(
// // 			(sum, row) => sum + flt(row.qty) * flt(row.rate),
// // 			0
// // 		),
// // 		precision("contract_value")
// // 	);
// // 	if (flt(frm.doc.contract_value) !== total) {
// // 		frm.set_value("contract_value", total);
// // 	}
// // }
// //
// // frappe.ui.form.on("Vendor Contract Items Table", {
// // 	qty: set_contract_value,
// // 	rate: set_contract_value,
// // 	vendor_contract_items_table_remove: set_contract_value,
// // });
// //
// // frappe.ui.form.on("Vendor Contract", {
// // 	setup(frm) {
// // 		frm.set_query("material_request", () => ({ filters: { docstatus: 1 } }));
// //
// // 		// Function form: Service Type is read each time the dropdown opens.
// // 		frm.set_query("item", "vendor_contract_items_table", () => ({
// // 			query: "erpnext.controllers.queries.item_query",
// // 			filters: vc_item_filters(frm),
// // 		}));
// // 	},
// //
// // 	onload(frm) {
// // 		load_hiring_item_groups(frm);
// // 		if (frm.is_new() && !frm.doc.company) {
// // 			frm.set_value("company", frappe.defaults.get_user_default("Company"));
// // 		}
// // 	},
// //
// // 	refresh(frm) {
// // 		const make_bo = () =>
// // 			frappe.model.open_mapped_doc({
// // 				method: "oerp_custom.overrides.vendor_contract.make_blanket_order",
// // 				frm,
// // 			});
// //
// // 		// "+" beside Blanket Order in the Connections area
// // 		frm.make_methods = {
// // 			"Blanket Order": () => {
// // 				if (frm.doc.docstatus !== 1) {
// // 					frappe.throw(__("Submit the Vendor Contract first."));
// // 				}
// // 				make_bo();
// // 			},
// // 		};
// //
// // 		// Cancel goes straight to the server rules (block if POs exist, else
// // 		// cancel the Blanket Orders), not through Frappe's "Cancel All" dialog,
// // 		// which would also offer to cancel the Purchase Orders.
// // 		frm.ignore_doctypes_on_cancel_all = ["Blanket Order", "Purchase Order"];
// //
// // 		// Submit creates the Blanket Order automatically; the button is only a
// // 		// fallback for a contract without an active one.
// // 		if (frm.doc.docstatus === 1) {
// // 			frappe.db
// // 				.count("Blanket Order", {
// // 					filters: { custom_vendor_contract: frm.doc.name, docstatus: ["<", 2] },
// // 				})
// // 				.then((count) => {
// // 					if (!count) {
// // 						frm.add_custom_button(__("Blanket Order"), make_bo, __("Create"));
// // 					}
// // 				});
// // 		}
// // 	},
// //
// // 	service_type(frm) {
// // 		if (frm.doc.service_type === "Hiring") {
// // 			load_hiring_item_groups(frm);
// // 		}
// // 		// Reg No in the item rows turns mandatory/optional with Contract Type.
// // 		frm.refresh_field("vendor_contract_items_table");
// // 		// Rows picked under the old Service Type may no longer fit.
// // 		if ((frm.doc.vendor_contract_items_table || []).some((r) => r.item)) {
// // 			frappe.show_alert({
// // 				message: __("Service Type changed: items that don't match will be blocked on save."),
// // 				indicator: "orange",
// // 			});
// // 		}
// // 	},
// // });
//
//
// //4th Dec 2026
//
// const VC_HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";
//
//
// async function load_hiring_item_groups(frm) {
//     if (frm._vc_hiring_groups) return;
//
//     const groups = await frappe.db.get_list("Item Group", {
//         filters: [
//             [
//                 "name",
//                 "descendants of (inclusive)",
//                 VC_HIRING_ITEM_GROUP
//             ]
//         ],
//         fields: ["name"],
//         limit: 500
//     });
//
//     frm._vc_hiring_groups = groups.map((g) => g.name);
// }
//
//
// function vc_item_filters(frm) {
//     const service_type = frm.doc.service_type;
//
//     if (service_type === "Material") {
//         return {
//             is_stock_item: 1
//         };
//     }
//
//     if (service_type === "Service") {
//         return {
//             is_stock_item: 0
//         };
//     }
//
//     if (service_type === "Hiring") {
//         return {
//             item_group: [
//                 "in",
//                 frm._vc_hiring_groups || [
//                     VC_HIRING_ITEM_GROUP
//                 ]
//             ]
//         };
//     }
//
//     if (service_type === "Assets") {
//         return {
//             is_fixed_asset: 1
//         };
//     }
//
//     return {};
// }
//
//
// function vc_is_superseded(frm) {
//     return frm.doc.custom_contract_status === "Superseded";
// }
//
//
// function vc_is_variation(frm) {
//     return cint(frm.doc.custom_is_variation_contract) === 1;
// }
//
//
// function vc_is_locked(frm) {
//     return vc_is_superseded(frm) || vc_is_variation(frm);
// }
//
//
// function set_contract_value(frm) {
//     if (frm.doc.docstatus !== 0) return;
//
//     const total = flt(
//         (frm.doc.vendor_contract_items_table || []).reduce(
//             (sum, row) => {
//
//                 if (vc_is_variation(frm)) {
//
//                     const ordered_qty = flt(
//                         row.custom_previously_ordered_qty
//                     );
//
//                     const ordered_value = flt(
//                         row.custom_previously_ordered_value
//                     );
//
//                     const outstanding_qty = Math.max(
//                         flt(row.qty) - ordered_qty,
//                         0
//                     );
//
//                     return (
//                         sum
//                         + ordered_value
//                         + outstanding_qty * flt(row.rate)
//                     );
//                 }
//
//                 return (
//                     sum + flt(row.qty) * flt(row.rate)
//                 );
//             },
//             0
//         ),
//         precision("contract_value")
//     );
//
//     if (flt(frm.doc.contract_value) !== total) {
//         frm.set_value("contract_value", total);
//     }
// }
//
//
// function vc_make_blanket_order(frm) {
//
//     if (frm.doc.docstatus !== 1) {
//         frappe.throw(
//             __("Submit the Vendor Contract first.")
//         );
//     }
//
//     if (vc_is_superseded(frm)) {
//         frappe.throw(
//             __(
//                 "This Vendor Contract has been superseded. " +
//                 "Please use the latest active Vendor Contract."
//             )
//         );
//     }
//
//     if (vc_is_variation(frm)) {
//         frappe.throw(
//             __(
//                 "Blanket Orders for Variation Contracts " +
//                 "are managed automatically through the " +
//                 "Contract Variation process."
//             )
//         );
//     }
//
//     frappe.model.open_mapped_doc({
//         method:
//             "oerp_custom.overrides.vendor_contract.make_blanket_order",
//         frm
//     });
// }
//
//
// function vc_add_variation_buttons(frm) {
//
//     const links = [
//         [
//             "Original Vendor Contract",
//             "Vendor Contract",
//             frm.doc.custom_original_vendor_contract
//         ],
//         [
//             "Previous Vendor Contract",
//             "Vendor Contract",
//             frm.doc.custom_previous_vendor_contract
//         ],
//         [
//             "Superseding Vendor Contract",
//             "Vendor Contract",
//             frm.doc.custom_superseded_by
//         ],
//         [
//             "Variation Material Request",
//             "Material Request",
//             frm.doc.custom_variation_material_request
//         ]
//     ];
//
//     links.forEach(([label, doctype, name]) => {
//
//         if (!name || name === frm.doc.name) return;
//
//         frm.add_custom_button(
//             __(label),
//             () => {
//                 frappe.set_route(
//                     "Form",
//                     doctype,
//                     name
//                 );
//             },
//             __("View")
//         );
//     });
//
//     if (!frm.doc.custom_variation_material_request &&
//         frm.doc.material_request) {
//
//         frm.add_custom_button(
//             __("Material Request"),
//             () => {
//                 frappe.set_route(
//                     "Form",
//                     "Material Request",
//                     frm.doc.material_request
//                 );
//             },
//             __("View")
//         );
//     }
//
//     const original_contract =
//         frm.doc.custom_original_vendor_contract
//         || frm.doc.name;
//
//     frm.add_custom_button(
//         __("Contract Variations"),
//         () => {
//             frappe.set_route(
//                 "List",
//                 "Vendor Contract",
//                 {
//                     custom_original_vendor_contract:
//                         original_contract
//                 }
//             );
//         },
//         __("View")
//     );
// }
//
//
// function vc_show_contract_status(frm) {
//
//     if (vc_is_superseded(frm)) {
//
//         frm.set_intro(
//             __(
//                 "This Vendor Contract has been superseded " +
//                 "by a Contract Variation."
//             ),
//             "orange"
//         );
//
//         return;
//     }
//
//     if (vc_is_variation(frm)) {
//
//         frm.set_intro(
//             __("Variation Vendor Contract No. {0}", [
//                 frm.doc.custom_variation_number
//             ]),
//             "blue"
//         );
//     }
// }
//
//
// async function vc_add_blanket_order_button(frm) {
//
//     if (frm.doc.docstatus !== 1) return;
//
//     if (vc_is_locked(frm)) return;
//
//     const contract_name = frm.doc.name;
//
//     const filters = {
//         custom_vendor_contract: contract_name,
//         docstatus: ["<", 2]
//     };
//
//     if (frm.fields_dict.custom_is_variation_contract) {
//         filters.custom_is_superseded = 0;
//     }
//
//     const count = await frappe.db.count(
//         "Blanket Order",
//         {
//             filters: filters
//         }
//     );
//
//     if (
//         frm.doc.name !== contract_name ||
//         frm.doc.docstatus !== 1 ||
//         vc_is_locked(frm)
//     ) {
//         return;
//     }
//
//     if (!count) {
//
//         frm.add_custom_button(
//             __("Blanket Order"),
//             () => {
//                 vc_make_blanket_order(frm);
//             },
//             __("Create")
//         );
//     }
// }
//
//
// frappe.ui.form.on("Vendor Contract Items Table", {
//
//     qty: set_contract_value,
//
//     rate: set_contract_value,
//
//     vendor_contract_items_table_remove:
//         set_contract_value
//
// });
//
//
// frappe.ui.form.on("Vendor Contract", {
//
//     setup(frm) {
//
//         frm.set_query("material_request", () => {
//
//             const filters = {
//                 docstatus: 1
//             };
//
//             if (
//                 frm.fields_dict.custom_is_variation_contract
//                 && !vc_is_variation(frm)
//             ) {
//                 filters.custom_is_contract_variation = 0;
//             }
//
//             return {
//                 filters: filters
//             };
//         });
//
//         frm.set_query(
//             "item",
//             "vendor_contract_items_table",
//             () => ({
//                 query:
//                     "erpnext.controllers.queries.item_query",
//
//                 filters: vc_item_filters(frm)
//             })
//         );
//
//         frm.set_query("cost_center", () => {
//             return {
//                 filters: {
//                     company: frm.doc.company,
//                     is_group: 0,
//                     disabled: 0
//                 }
//             };
//         });
//     },
//
//
//     onload(frm) {
//
//         load_hiring_item_groups(frm);
//
//         if (frm.is_new() && !frm.doc.company) {
//
//             frm.set_value(
//                 "company",
//                 frappe.defaults.get_user_default("Company")
//             );
//         }
//     },
//
//
//     refresh(frm) {
//
//         frm.make_methods = {
//             ...(frm.make_methods || {}),
//
//             "Blanket Order": () => {
//                 vc_make_blanket_order(frm);
//             }
//         };
//
//         frm.ignore_doctypes_on_cancel_all = [
//             "Blanket Order",
//             "Purchase Order"
//         ];
//
//         frm.set_df_property(
//             "contract_value",
//             "read_only",
//             1
//         );
//
//         if (frm.doc.docstatus === 0) {
//
//             set_contract_value(frm);
//         }
//
//         if (frm.doc.docstatus !== 1) return;
//
//         if (frm.fields_dict.custom_is_variation_contract) {
//
//             vc_add_variation_buttons(frm);
//
//             vc_show_contract_status(frm);
//         }
//
//         if (vc_is_locked(frm)) {
//
//             frm.remove_custom_button(
//                 __("Blanket Order"),
//                 __("Create")
//             );
//
//             return;
//         }
//
//         vc_add_blanket_order_button(frm);
//     },
//
//
//     service_type(frm) {
//
//         if (frm.doc.service_type === "Hiring") {
//
//             load_hiring_item_groups(frm);
//         }
//
//         frm.refresh_field(
//             "vendor_contract_items_table"
//         );
//
//         if (
//             (frm.doc.vendor_contract_items_table || [])
//                 .some((r) => r.item)
//         ) {
//
//             frappe.show_alert({
//                 message: __(
//                     "Service Type changed: items that don't " +
//                     "match will be blocked on save."
//                 ),
//                 indicator: "orange"
//             });
//         }
//     }
//
// });
//
//
// frappe.ui.form.on("Vendor Contract", {
//     vat_applicable(frm) {
//         return set_contract_items_vat(frm);
//     },
//
//     company(frm) {
//         return set_contract_items_vat(frm);
//         frm.set_value("cost_center", "");
// },
// });
//
// frappe.ui.form.on("Vendor Contract Items Table", {
//     vendor_contract_items_table_add(frm, cdt, cdn) {
//         return set_contract_items_vat(frm);
//     },
//
//     item(frm, cdt, cdn) {
//         return set_contract_items_vat(frm);
//     }
// });
//
// async function set_contract_items_vat(frm) {
//     const company = frm.doc.company;
//     const vat_applicable = cint(frm.doc.vat_applicable);
//
//     let tax_template = "";
//
//     if (vat_applicable && company) {
//         const response = await frappe.call({
//             method: "oerp_custom.doctype_functions.vendor_contract.get_company_vat_template",
//             args: {
//                 company: company
//             }
//         });
//
//         tax_template = response.message || "";
//     }
//
//     if (
//         frm.doc.company !== company ||
//         cint(frm.doc.vat_applicable) !== vat_applicable
//     ) {
//         return;
//     }
//
//     for (const row of frm.doc.vendor_contract_items_table || []) {
//         await frappe.model.set_value(
//             row.doctype,
//             row.name,
//             "item_tax_template",
//             tax_template
//         );
//     }
//
//     frm.refresh_field("vendor_contract_items_table");
// }
// // Additional Details: GL Account / WBS of the contract's company; Contingency shows only while a
// // line item is priced Reimbursable / Cost-Plus / Price Book (the server clears it otherwise).
// frappe.ui.form.on("Vendor Contract", {
//     setup(frm) {
//         frm.set_query("gl_account", () => ({
//             filters: { company: frm.doc.company, is_group: 0 }
//         }));
//         frm.set_query("wbs", () => ({
//             filters: { company: frm.doc.company }
//         }));
//     },
//
//     abg_basis(frm) {
//         frm.set_value(frm.doc.abg_basis === "Percentage" ? "abg_amount" : "abg_percentage", 0);
//     }
// });
//
// frappe.ui.form.on("Vendor Contract Items Table", {
//     price_basis(frm) {
//         frm.refresh_field("contingency");
//     },
//
//     vendor_contract_items_table_remove(frm) {
//         frm.refresh_field("contingency");
//     }
// });


// // Vendor Contract form.
// //
// // - Item dropdown in "Vendor Contract Items Table" follows Service Type:
// //     Material -> stock items only (Maintain Stock = 1)
// //     Service  -> non-stock items only (Maintain Stock = 0)
// //     Hiring   -> items in item group "Vehicle/Equipment Hiring" or below
// //     Assets   -> fixed asset items only (Is Fixed Asset = 1)
// //   Re-checked on save in oerp_custom.overrides.vendor_contract.validate_items_for_service_type.
// // - Contract Type (fieldname service_type) = Hiring: Cost Center and Total
// //   Operational Hours are shown and Reg No is mandatory on item rows (depends_on in the doctype;
// //   server re-check: oerp_custom.overrides.vendor_contract.validate_hiring_fields).
// // - Submit creates and submits the Blanket Order automatically (server:
// //   create_blanket_order_on_submit). Create > Blanket Order shows only when
// //   the contract has no active Blanket Order.
// // - Cancel: blocked if any linked Blanket Order has a Purchase Order;
// //   otherwise the Blanket Orders are cancelled with the contract.
// // - material_request: only submitted Material Requests can be picked.
// // - Contract Value is read-only: sum of qty * rate, updated live and on save.
//
// // Keep in sync with HIRING_ITEM_GROUP in overrides/vendor_contract.py
// const VC_HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";
//
// // ERPNext's item_query only accepts simple operators (=, in, like, ...), not
// // "descendants of", so the Hiring group and its sub-groups are loaded once
// // and passed as an "in" list.
// async function load_hiring_item_groups(frm) {
// 	if (frm._vc_hiring_groups) return;
// 	const groups = await frappe.db.get_list("Item Group", {
// 		filters: [["name", "descendants of (inclusive)", VC_HIRING_ITEM_GROUP]],
// 		fields: ["name"],
// 		limit: 500,
// 	});
// 	frm._vc_hiring_groups = groups.map((g) => g.name);
// }
//
// function vc_item_filters(frm) {
// 	const service_type = frm.doc.service_type;
// 	if (service_type === "Material") {
// 		return { is_stock_item: 1 };
// 	}
// 	if (service_type === "Service") {
// 		return { is_stock_item: 0 };
// 	}
// 	if (service_type === "Hiring") {
// 		return { item_group: ["in", frm._vc_hiring_groups || [VC_HIRING_ITEM_GROUP]] };
// 	}
// 	if (service_type === "Assets") {
// 		return { is_fixed_asset: 1 };
// 	}
// 	return {};
// }
//
// // Contract Value = sum(qty * rate) of the item rows. Same formula on save in
// // oerp_custom.overrides.vendor_contract.set_contract_value.
// function set_contract_value(frm) {
// 	if (frm.doc.docstatus !== 0) return;
// 	const total = flt(
// 		(frm.doc.vendor_contract_items_table || []).reduce(
// 			(sum, row) => sum + flt(row.qty) * flt(row.rate),
// 			0
// 		),
// 		precision("contract_value")
// 	);
// 	if (flt(frm.doc.contract_value) !== total) {
// 		frm.set_value("contract_value", total);
// 	}
// }
//
// frappe.ui.form.on("Vendor Contract Items Table", {
// 	qty: set_contract_value,
// 	rate: set_contract_value,
// 	vendor_contract_items_table_remove: set_contract_value,
// });
//
// frappe.ui.form.on("Vendor Contract", {
// 	setup(frm) {
// 		frm.set_query("material_request", () => ({ filters: { docstatus: 1 } }));
//
// 		// Function form: Service Type is read each time the dropdown opens.
// 		frm.set_query("item", "vendor_contract_items_table", () => ({
// 			query: "erpnext.controllers.queries.item_query",
// 			filters: vc_item_filters(frm),
// 		}));
// 	},
//
// 	onload(frm) {
// 		load_hiring_item_groups(frm);
// 		if (frm.is_new() && !frm.doc.company) {
// 			frm.set_value("company", frappe.defaults.get_user_default("Company"));
// 		}
// 	},
//
// 	refresh(frm) {
// 		const make_bo = () =>
// 			frappe.model.open_mapped_doc({
// 				method: "oerp_custom.overrides.vendor_contract.make_blanket_order",
// 				frm,
// 			});
//
// 		// "+" beside Blanket Order in the Connections area
// 		frm.make_methods = {
// 			"Blanket Order": () => {
// 				if (frm.doc.docstatus !== 1) {
// 					frappe.throw(__("Submit the Vendor Contract first."));
// 				}
// 				make_bo();
// 			},
// 		};
//
// 		// Cancel goes straight to the server rules (block if POs exist, else
// 		// cancel the Blanket Orders), not through Frappe's "Cancel All" dialog,
// 		// which would also offer to cancel the Purchase Orders.
// 		frm.ignore_doctypes_on_cancel_all = ["Blanket Order", "Purchase Order"];
//
// 		// Submit creates the Blanket Order automatically; the button is only a
// 		// fallback for a contract without an active one.
// 		if (frm.doc.docstatus === 1) {
// 			frappe.db
// 				.count("Blanket Order", {
// 					filters: { custom_vendor_contract: frm.doc.name, docstatus: ["<", 2] },
// 				})
// 				.then((count) => {
// 					if (!count) {
// 						frm.add_custom_button(__("Blanket Order"), make_bo, __("Create"));
// 					}
// 				});
// 		}
// 	},
//
// 	service_type(frm) {
// 		if (frm.doc.service_type === "Hiring") {
// 			load_hiring_item_groups(frm);
// 		}
// 		// Reg No in the item rows turns mandatory/optional with Contract Type.
// 		frm.refresh_field("vendor_contract_items_table");
// 		// Rows picked under the old Service Type may no longer fit.
// 		if ((frm.doc.vendor_contract_items_table || []).some((r) => r.item)) {
// 			frappe.show_alert({
// 				message: __("Service Type changed: items that don't match will be blocked on save."),
// 				indicator: "orange",
// 			});
// 		}
// 	},
// });


//4th Dec 2026

const VC_HIRING_ITEM_GROUP = "Vehicle/Equipment Hiring";


async function load_hiring_item_groups(frm) {
    if (frm._vc_hiring_groups) return;

    const groups = await frappe.db.get_list("Item Group", {
        filters: [
            [
                "name",
                "descendants of (inclusive)",
                VC_HIRING_ITEM_GROUP
            ]
        ],
        fields: ["name"],
        limit: 500
    });

    frm._vc_hiring_groups = groups.map((g) => g.name);
}


function vc_item_filters(frm) {
    const service_type = frm.doc.service_type;

    if (service_type === "Material") {
        return {
            is_stock_item: 1
        };
    }

    if (service_type === "Service") {
        return {
            is_stock_item: 0
        };
    }

    if (service_type === "Hiring") {
        return {
            item_group: [
                "in",
                frm._vc_hiring_groups || [
                    VC_HIRING_ITEM_GROUP
                ]
            ]
        };
    }

    if (service_type === "Assets") {
        return {
            is_fixed_asset: 1
        };
    }

    return {};
}


function vc_is_superseded(frm) {
    return frm.doc.custom_contract_status === "Superseded";
}


function vc_is_variation(frm) {
    return cint(frm.doc.custom_is_variation_contract) === 1;
}


function vc_is_locked(frm) {
    return vc_is_superseded(frm) || vc_is_variation(frm);
}


function set_contract_value(frm) {
    if (frm.doc.docstatus !== 0) return;

    const total = flt(
        (frm.doc.vendor_contract_items_table || []).reduce(
            (sum, row) => {

                if (vc_is_variation(frm)) {

                    const ordered_qty = flt(
                        row.custom_previously_ordered_qty
                    );

                    const ordered_value = flt(
                        row.custom_previously_ordered_value
                    );

                    const outstanding_qty = Math.max(
                        flt(row.qty) - ordered_qty,
                        0
                    );

                    return (
                        sum
                        + ordered_value
                        + outstanding_qty * flt(row.rate)
                    );
                }

                return (
                    sum + flt(row.qty) * flt(row.rate)
                );
            },
            0
        ),
        precision("contract_value")
    );

    if (flt(frm.doc.contract_value) !== total) {
        frm.set_value("contract_value", total);
    }
}


function vc_make_blanket_order(frm) {

    if (frm.doc.docstatus !== 1) {
        frappe.throw(
            __("Submit the Vendor Contract first.")
        );
    }

    if (vc_is_superseded(frm)) {
        frappe.throw(
            __(
                "This Vendor Contract has been superseded. " +
                "Please use the latest active Vendor Contract."
            )
        );
    }

    if (vc_is_variation(frm)) {
        frappe.throw(
            __(
                "Blanket Orders for Variation Contracts " +
                "are managed automatically through the " +
                "Contract Variation process."
            )
        );
    }

    frappe.model.open_mapped_doc({
        method:
            "oerp_custom.overrides.vendor_contract.make_blanket_order",
        frm
    });
}


function vc_add_variation_buttons(frm) {

    const links = [
        [
            "Original Vendor Contract",
            "Vendor Contract",
            frm.doc.custom_original_vendor_contract
        ],
        [
            "Previous Vendor Contract",
            "Vendor Contract",
            frm.doc.custom_previous_vendor_contract
        ],
        [
            "Superseding Vendor Contract",
            "Vendor Contract",
            frm.doc.custom_superseded_by
        ],
        [
            "Variation Material Request",
            "Material Request",
            frm.doc.custom_variation_material_request
        ]
    ];

    links.forEach(([label, doctype, name]) => {

        if (!name || name === frm.doc.name) return;

        frm.add_custom_button(
            __(label),
            () => {
                frappe.set_route(
                    "Form",
                    doctype,
                    name
                );
            },
            __("View")
        );
    });

    if (!frm.doc.custom_variation_material_request &&
        frm.doc.material_request) {

        frm.add_custom_button(
            __("Material Request"),
            () => {
                frappe.set_route(
                    "Form",
                    "Material Request",
                    frm.doc.material_request
                );
            },
            __("View")
        );
    }

    const original_contract =
        frm.doc.custom_original_vendor_contract
        || frm.doc.name;

    frm.add_custom_button(
        __("Contract Variations"),
        () => {
            frappe.set_route(
                "List",
                "Vendor Contract",
                {
                    custom_original_vendor_contract:
                        original_contract
                }
            );
        },
        __("View")
    );
}


function vc_show_contract_status(frm) {

    if (vc_is_superseded(frm)) {

        frm.set_intro(
            __(
                "This Vendor Contract has been superseded " +
                "by a Contract Variation."
            ),
            "orange"
        );

        return;
    }

    if (vc_is_variation(frm)) {

        frm.set_intro(
            __("Variation Vendor Contract No. {0}", [
                frm.doc.custom_variation_number
            ]),
            "blue"
        );
    }
}


async function vc_add_blanket_order_button(frm) {

    if (frm.doc.docstatus !== 1) return;

    if (vc_is_locked(frm)) return;

    const contract_name = frm.doc.name;

    const filters = {
        custom_vendor_contract: contract_name,
        docstatus: ["<", 2]
    };

    if (frm.fields_dict.custom_is_variation_contract) {
        filters.custom_is_superseded = 0;
    }

    const count = await frappe.db.count(
        "Blanket Order",
        {
            filters: filters
        }
    );

    if (
        frm.doc.name !== contract_name ||
        frm.doc.docstatus !== 1 ||
        vc_is_locked(frm)
    ) {
        return;
    }

    if (!count) {

        frm.add_custom_button(
            __("Blanket Order"),
            () => {
                vc_make_blanket_order(frm);
            },
            __("Create")
        );
    }
}


frappe.ui.form.on("Vendor Contract Items Table", {

    qty: set_contract_value,

    rate: set_contract_value,

    vendor_contract_items_table_remove:
        set_contract_value

});


frappe.ui.form.on("Vendor Contract", {

    setup(frm) {

        frm.set_query("material_request", () => {

            const filters = {
                docstatus: 1
            };

            if (
                frm.fields_dict.custom_is_variation_contract
                && !vc_is_variation(frm)
            ) {
                filters.custom_is_contract_variation = 0;
            }

            return {
                filters: filters
            };
        });

        frm.set_query(
            "item",
            "vendor_contract_items_table",
            () => ({
                query:
                    "erpnext.controllers.queries.item_query",

                filters: vc_item_filters(frm)
            })
        );

        frm.set_query("cost_center", () => {
            return {
                filters: {
                    company: frm.doc.company,
                    is_group: 0,
                    disabled: 0
                }
            };
        });
        frm.set_query("department", () => {
            return {
                filters: {
                    company: frm.doc.company,
                    is_group: 0,
                    disabled: 0
                }
            };
        });
    },


    onload(frm) {

        load_hiring_item_groups(frm);

        if (frm.is_new() && !frm.doc.company) {

            frm.set_value(
                "company",
                frappe.defaults.get_user_default("Company")
            );
        }
    },


    refresh(frm) {

        frm.make_methods = {
            ...(frm.make_methods || {}),

            "Blanket Order": () => {
                vc_make_blanket_order(frm);
            }
        };

        frm.ignore_doctypes_on_cancel_all = [
            "Blanket Order",
            "Purchase Order"
        ];

        frm.set_df_property(
            "contract_value",
            "read_only",
            1
        );

        if (frm.doc.docstatus === 0) {

            set_contract_value(frm);
        }

        if (frm.doc.docstatus !== 1) return;

        if (frm.fields_dict.custom_is_variation_contract) {

            vc_add_variation_buttons(frm);

            vc_show_contract_status(frm);
        }

        if (vc_is_locked(frm)) {

            frm.remove_custom_button(
                __("Blanket Order"),
                __("Create")
            );

            return;
        }

        vc_add_blanket_order_button(frm);
    },


    service_type(frm) {

        if (frm.doc.service_type === "Hiring") {

            load_hiring_item_groups(frm);
        }

        frm.refresh_field(
            "vendor_contract_items_table"
        );

        if (
            (frm.doc.vendor_contract_items_table || [])
                .some((r) => r.item)
        ) {

            frappe.show_alert({
                message: __(
                    "Service Type changed: items that don't " +
                    "match will be blocked on save."
                ),
                indicator: "orange"
            });
        }
    }

});


frappe.ui.form.on("Vendor Contract", {
    vat_applicable(frm) {
        return set_contract_items_vat(frm);
    },

    company(frm) {
        return set_contract_items_vat(frm);
        frm.set_value("cost_center", "");
},
});

frappe.ui.form.on("Vendor Contract Items Table", {
    vendor_contract_items_table_add(frm, cdt, cdn) {
        return set_contract_items_vat(frm);
    },

    item(frm, cdt, cdn) {
        return set_contract_items_vat(frm);
    }
});

async function set_contract_items_vat(frm) {
    if (frm.doc.custom_supplier_quotation) return;
    const company = frm.doc.company;
    const vat_applicable = cint(frm.doc.vat_applicable);

    let tax_template = "";

    if (vat_applicable && company) {
        const response = await frappe.call({
            method: "oerp_custom.doctype_functions.vendor_contract.get_company_vat_template",
            args: {
                company: company
            }
        });

        tax_template = response.message || "";
    }

    if (
        frm.doc.company !== company ||
        cint(frm.doc.vat_applicable) !== vat_applicable
    ) {
        return;
    }

    for (const row of frm.doc.vendor_contract_items_table || []) {
        await frappe.model.set_value(
            row.doctype,
            row.name,
            "item_tax_template",
            tax_template
        );
    }

    frm.refresh_field("vendor_contract_items_table");
}
// Additional Details: GL Account / WBS of the contract's company; Contingency shows only while a
// line item is priced Reimbursable / Cost-Plus / Price Book (the server clears it otherwise).
frappe.ui.form.on("Vendor Contract", {
    setup(frm) {
        frm.set_query("gl_account", () => ({
            filters: { company: frm.doc.company, is_group: 0 }
        }));
        frm.set_query("wbs", () => ({
            filters: { company: frm.doc.company }
        }));
    },

    abg_basis(frm) {
        frm.set_value(frm.doc.abg_basis === "Percentage" ? "abg_amount" : "abg_percentage", 0);
    }
});

frappe.ui.form.on("Vendor Contract Items Table", {
    price_basis(frm) {
        frm.refresh_field("contingency");
    },

    vendor_contract_items_table_remove(frm) {
        frm.refresh_field("contingency");
    }
});
