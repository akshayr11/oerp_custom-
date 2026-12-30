// // Purchase Order form.
// //
// // Vendor Contract on item rows
// // ----------------------------
// // Each Purchase Order Item row carries its own Vendor Contract link. Its
// // dropdown is narrowed twice: to the header's supplier, and to contracts that
// // actually list that row's item. When exactly one contract covers the item it
// // is filled in automatically; when several do, the row is left blank and the
// // (already filtered) dropdown is the pick list.
// //
// // Whenever a row gets a contract (auto-resolved or picked manually) that
// // contract's rate for this item is pulled in too. The auto-resolve path gets
// // the rate for free from get_contract_item_details; a manual pick from the
// // dropdown triggers a small follow-up call via get_contract_item_rate.
// //
// // The reverse also holds: whenever a row ends up WITHOUT a contract (cleared
// // by hand, or resolve_row_contract finding none, or several left for the
// // user to pick) the rate is reset to that row's own price_list_rate, so it
// // never keeps a stale contract rate that no longer applies.
// //
// // Rows that come from a Blanket Order are exempt from all rate changes above:
// // their rate is fixed by the Blanket Order (see "Blanket Order" below).
// //
// // This is not tied to purchase_type - it applies to every Purchase Order.
// // Both conditions are re-checked server-side in
// // oerp_custom.overrides.purchase_order, since the API and Data Import never
// // touch this file.
// //
// // Naming series
// // -------------
// // Service POs use PUR-SER-.YYYY.-.####, Contract POs PUR-CON-.YYYY.-.####; everything else keeps the standard
// // PUR-ORD-.YYYY.- default. A PO made from a Blanket Order gets "BLR-" in
// // front of its final name on the server (purchase_order.prefix_blanket_order_po_name),
// // not in the series. The same mapping is enforced server-side in
// // oerp_custom.overrides.service_naming.apply_po_naming, and a PO created from
// // a service Material Request arrives with type, service type and series
// // already set by the make_purchase_order override.
// //
// // When items are pulled in via "Get Items From" a Material Request (rather
// // than mapped from a Supplier Quotation), nothing fires purchase_type
// // manually - so set_service_type_from_items below detects a service Material
// // Request from the row's link and sets purchase_type itself, which then
// // drives naming_series through the same handler.
// //
// // Blanket Order
// // -------------
// // - purchase_type is taken from the Blanket Order's service_type (server:
// //   oerp_custom.overrides.purchase_order.make_purchase_order_from_blanket_order;
// //   set_purchase_type_from_blanket_order re-syncs here so the series handler fires).
// // - Rate and Item Tax Template are read-only on Blanket Order rows, via
// //   read_only_depends_on on the grid columns. Item Tax Template is the Blanket
// //   Order row's custom_item_tax_template, set on the server (server re-check:
// //   oerp_custom.overrides.purchase_order.validate_blanket_order_rate).
// // - Qty entry on a Blanket Order row:
// //     qty < remaining  -> accepted, no dialog
// //     qty > remaining  -> "Quantity Exceeded" message first, then the
// //                         confirmation below
// //     qty = remaining  -> confirmation: "uses all remaining qty, confirm?"
// //   Yes sets the row qty to the remaining qty; No puts the previous qty back.
// //   "Remaining" is the Blanket Order's qty - ordered_qty, minus what other
// //   rows of this PO already take for the same Blanket Order + item.
// // - Save re-checks rows that were never typed (prefilled from the Blanket
// //   Order with the full remaining qty) and not yet confirmed.
//
// const PO_SERIES_BY_TYPE = {
// 	Contract: "PUR-CON-.YYYY.-.####",
// 	Service: "PUR-SER-.YYYY.-.####",
// };
// const PO_DEFAULT_SERIES = "PUR-ORD-.YYYY.-";
// // Series for this PO by purchase_type. The BLR- prefix for Blanket Order POs
// // is added to the final name on the server, not here.
// function po_series(frm) {
// 	return PO_SERIES_BY_TYPE[frm.doc.purchase_type] || PO_DEFAULT_SERIES;
// }
//
// // Blanket Order service_type -> Purchase Order purchase_type.
// // Keep in sync with BO_TO_PO_TYPE in overrides/purchase_order.py
// // const BO_TO_PO_TYPE = {
// // 	Material: "Material",
// // 	Service: "Service",
// // 	Hiring: "Hiring",
// // 	Assets: "Assets",
// // };
//
// const BO_TO_PO_TYPE = {
//     Material: "Material",
//     Service: "Service",
//     Hiring: "Service",
//     Assets: "Asset",
//     Asset: "Asset",
// };
//
// frappe.ui.form.on("Purchase Order", {
// 	onload(frm) {
// 		lock_blanket_order_rates(frm);
// 	},
//
// 	refresh(frm) {
// 		set_contract_query(frm);
// 		set_service_type_from_items(frm);
// 		set_purchase_type_from_blanket_order(frm);
// 		lock_blanket_order_rates(frm);
// 		hide_material_request_and_product_bundle_for_non_system_managers(frm);
// 		remember_row_qtys(frm);
// 		add_hiring_buttons(frm);
// 	},
//
// 	items_add(frm) {
// 		set_service_type_from_items(frm);
// 	},
//
// 	// async before_save(frm) {
// 	// 	// Safety net: rows prefilled from the Blanket Order were never typed.
// 	// 	const full = await get_full_blanket_usage(frm);
// 	// 	if (full.length && !(await ask_full_blanket_usage(frm, full))) {
// 	// 		frappe.validated = false; // stops the save
// 	// 	}
// 	// },
//
//     async before_save(frm) {
//         if (frm.doc.docstatus !== 0) {
//             return;
//         }
//
//         const full = await get_full_blanket_usage(frm);
//
//         if (
//             full.length &&
//             !(await ask_full_blanket_usage(frm, full))
//         ) {
//             frappe.validated = false;
//         }
//     },
//
// 	purchase_type(frm) {
// 		if (!frm.is_new()) {
// 			// The document is already numbered; the server will warn if the
// 			// series no longer matches. Do not fight the name here.
// 			return;
// 		}
// 		frm.set_value("naming_series", po_series(frm));
// 		if (frm.doc.purchase_type !== "Service" && frm.doc.custom_service_type) {
// 			frm.set_value("custom_service_type", null);
// 		}
// 	},
//
// 	supplier(frm) {
// 		// Every row's contract belonged to the previous supplier.
// 		refresh_row_contracts(frm);
// 	},
// });
//
// frappe.ui.form.on("Purchase Order Item", {
// 	item_code(frm, cdt, cdn) {
// 		const row = locals[cdt][cdn];
//
// 		// The contract already on the row was resolved for the previous item
// 		// and may not cover the new one - drop it before re-resolving.
// 		if (row.custom_vendor_contract) {
// 			frappe.model.set_value(cdt, cdn, "custom_vendor_contract", null);
// 		}
//
// 		resolve_row_contract(frm, cdt, cdn);
// 	},
//
// 	custom_vendor_contract(frm, cdt, cdn) {
// 		// Only needed for a manual pick from the dropdown - the auto-resolve
// 		// path in resolve_row_contract already sets the rate directly.
// 		if (frm._skip_contract_rate_fetch) {
// 			return;
// 		}
//
// 		const row = locals[cdt][cdn];
// 		if (row.custom_vendor_contract) {
// 			fetch_contract_rate(frm, cdt, cdn);
// 		} else {
// 			// Contract was cleared - the rate must not stay pinned to a
// 			// contract that no longer applies to this row.
// 			reset_rate_to_price_list(frm, cdt, cdn);
// 		}
// 	},
//
// 	blanket_order(frm) {
// 		lock_blanket_order_rates(frm);
// 		set_purchase_type_from_blanket_order(frm);
// 	},
//
// 	qty(frm, cdt, cdn) {
// 		return check_blanket_order_qty(frm, cdt, cdn);
// 	},
// });
//
// // Under "Get Items From", "Material Request" and "Product Bundle" are
// // System Manager only, by request; "Supplier Quotation" in the same group
// // stays visible to everyone. Under "Tools", "Update Rate as per Last
// // Purchase" and "Link to Material Request" are System Manager only too,
// // same request. Runs after core's own refresh handler has already built
// // both groups (this app's doctype_js loads after erpnext's, per apps.txt
// // order), so the buttons already exist to remove.
// function hide_material_request_and_product_bundle_for_non_system_managers(frm) {
// 	if (frappe.user.has_role("System Manager")) return;
//
// 	frm.remove_custom_button("Material Request", "Get Items From");
// 	frm.remove_custom_button("Product Bundle", "Get Items From");
// 	frm.remove_custom_button("Update Rate as per Last Purchase", "Tools");
// 	frm.remove_custom_button("Link to Material Request", "Tools");
// }
//
// function resolve_row_contract(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	if (!row || !row.item_code || !frm.doc.supplier) {
// 		return;
// 	}
//
// 	frappe.call({
// 		method: "oerp_custom.queries.get_contract_item_details",
// 		args: { vendor: frm.doc.supplier, item: row.item_code },
// 		callback(r) {
// 			const data = r.message || {};
//
// 			if (data.contract) {
// 				// Guard flag so the custom_vendor_contract trigger below
// 				// doesn't fire a redundant get_contract_item_rate call -
// 				// we already have the rate right here.
// 				frm._skip_contract_rate_fetch = true;
// 				frappe.model.set_value(cdt, cdn, "custom_vendor_contract", data.contract);
// 				frm._skip_contract_rate_fetch = false;
//
// 				// Blanket Order rows keep the Blanket Order rate.
// 				if (data.rate !== undefined && data.rate !== null && !row.blanket_order) {
// 					frappe.model.set_value(cdt, cdn, "rate", data.rate);
// 				}
// 			} else if (data.contract_count > 1) {
// 				// Left blank on purpose - the dropdown on this row is already
// 				// filtered down to these, so the pick is a short one.
// 				frappe.show_alert({
// 					message: __("Row {0}: {1} contracts cover {2} - pick one.", [
// 						row.idx,
// 						data.contract_count,
// 						row.item_code,
// 					]),
// 					indicator: "orange",
// 				});
// 			}
// 			// contract_count === 0 or ambiguous (>1): no contract applies to
// 			// this row (yet), so the rate must not be left over from a
// 			// previous contract or a previous item/supplier.
// 			if (!data.contract) {
// 				reset_rate_to_price_list(frm, cdt, cdn);
// 			}
// 		},
// 	});
// }
//
// function reset_rate_to_price_list(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	// Blanket Order rows keep the Blanket Order rate.
// 	if (!row || row.blanket_order) {
// 		return;
// 	}
// 	frappe.model.set_value(cdt, cdn, "rate", row.price_list_rate || 0);
// }
//
// function fetch_contract_rate(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	// Blanket Order rows keep the Blanket Order rate.
// 	if (!row || !row.custom_vendor_contract || !row.item_code || row.blanket_order) {
// 		return;
// 	}
//
// 	frappe.call({
// 		method: "oerp_custom.queries.get_contract_item_rate",
// 		args: { contract: row.custom_vendor_contract, item: row.item_code },
// 		callback(r) {
// 			const rate = r.message;
// 			if (rate !== undefined && rate !== null) {
// 				frappe.model.set_value(cdt, cdn, "rate", rate);
// 			}
// 		},
// 	});
// }
//
// function refresh_row_contracts(frm) {
// 	(frm.doc.items || []).forEach((row) => {
// 		if (row.custom_vendor_contract) {
// 			frappe.model.set_value(row.doctype, row.name, "custom_vendor_contract", null);
// 		}
// 		resolve_row_contract(frm, row.doctype, row.name);
// 	});
// }
//
// function set_contract_query(frm) {
// 	// This supplier's live contracts that list this row's item.
// 	frm.set_query("custom_vendor_contract", "items", (doc, cdt, cdn) => {
// 		const row = locals[cdt][cdn] || {};
// 		return {
// 			query: "oerp_custom.queries.vendor_contracts",
// 			filters: {
// 				vendor: doc.supplier,
// 				item: row.item_code,
// 			},
// 		};
// 	});
// }
//
// function set_service_type_from_items(frm) {
// 	// Only worth doing on a not-yet-named document - an existing PO's
// 	// purchase_type/series shouldn't be rewritten just because it refreshed.
// 	if (!frm.is_new()) {
// 		return;
// 	}
//
// 	const row = (frm.doc.items || []).find((r) => r.material_request);
// 	if (!row || !row.material_request) {
// 		return;
// 	}
//
// 	frappe.db
// 		.get_value("Material Request", row.material_request, [
// 			"custom_service_type",
// 			"custom_by_service_",
// 		])
// 		.then((r) => {
// 			const data = r.message || {};
//
// 			if (data.custom_service_type && !frm.doc.custom_service_type) {
// 				frm.set_value("custom_service_type", data.custom_service_type);
// 			}
//
// 			// If the source Material Request was a service request, mirror
// 			// that here - setting purchase_type triggers the handler above,
// 			// which applies the matching naming_series in one place.
// 			if (data.custom_by_service_ && frm.doc.purchase_type !== "Service") {
// 				frm.set_value("purchase_type", "Service");
// 			} else if (PO_SERIES_BY_TYPE[frm.doc.purchase_type]) {
// 				// purchase_type already matches or was independently set -
// 				// just make sure naming_series agrees with it.
// 				frm.set_value("naming_series", po_series(frm));
// 			}
// 		});
// }
//
// // ---------------------------------------------------------------------------
// // Blanket Order
// // ---------------------------------------------------------------------------
//
// function set_purchase_type_from_blanket_order(frm) {
// 	// Once per new document; an existing PO's type/series stays as numbered.
// 	if (!frm.is_new() || frm._bo_type_synced) {
// 		return;
// 	}
// 	const row = (frm.doc.items || []).find((r) => r.blanket_order);
// 	if (!row) {
// 		return;
// 	}
// 	frm._bo_type_synced = true;
//
// 	frappe.db.get_value("Blanket Order", row.blanket_order, "custom_contract_service_type").then((r) => {
// 		const service_type = (r.message || {}).custom_contract_service_type;
// 		const purchase_type = BO_TO_PO_TYPE[service_type];
// 		const df = frappe.meta.get_docfield("Purchase Order", "purchase_type");
// 		const allowed = ((df && df.options) || "").split("\n");
//
// 		if (purchase_type && allowed.includes(purchase_type) && frm.doc.purchase_type !== purchase_type) {
// 			frm.set_value("purchase_type", purchase_type); // fires the series handler
// 		} else {
// 			// Server already set purchase_type; align naming_series with it.
// 			frm.trigger("purchase_type");
// 		}
// 	});
// }
//
// // function lock_blanket_order_rates_old(frm) {
// // 	// Evaluated per row by the grid, both inline and in the row editor.
// // 	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
// // 	if (!grid) {
// // 		return;
// // 	}
// // 	// Rate and Price List Rate come from the Blanket Order; discount/margin would change the rate.
// // 	[
// // 		"rate",
// // 		"price_list_rate",
// // 		"discount_percentage",
// // 		"discount_amount",
// // 		"margin_type",
// // 		"margin_rate_or_amount",
// // 	].forEach((field) => grid.update_docfield_property(field, "read_only_depends_on", "eval:doc.blanket_order"));
// // 	// VAT comes from the Blanket Order row (server: apply_blanket_order_item_tax).
// // 	grid.update_docfield_property("item_tax_template", "read_only_depends_on", "eval:doc.blanket_order");
// // 	frm.refresh_field("items");
// // }
//
// function lock_blanket_order_rates_old(frm) {
//     const grid = frm.fields_dict.items &&
//         frm.fields_dict.items.grid;
//
//     if (!grid) {
//         return;
//     }
//
//     const fields = [
//         "price_list_rate",
//         "rate",
//         "discount_percentage",
//         "discount_amount",
//         "margin_type",
//         "margin_rate_or_amount",
//         "item_tax_template",
//         "vat_code"
//     ];
//
//     for (const fieldname of fields) {
//         if (
//             frappe.meta.get_docfield(
//                 "Purchase Order Item",
//                 fieldname
//             )
//         ) {
//             grid.update_docfield_property(
//                 fieldname,
//                 "read_only_depends_on",
//                 "eval:doc.blanket_order"
//             );
//         }
//     }
//
//     frm.refresh_field("items");
// }
//
//
// function lock_blanket_order_rates(frm) {
//     const grid = frm.fields_dict.items &&
//         frm.fields_dict.items.grid;
//
//     if (!grid) {
//         return;
//     }
//
//     const fields = [
//         "price_list_rate",
//         "rate",
//         "discount_percentage",
//         "discount_amount",
//         "margin_type",
//         "margin_rate_or_amount",
//         "item_tax_template",
//         "vat_code"
//     ];
//
//     for (const fieldname of fields) {
//         if (
//             frappe.meta.get_docfield(
//                 "Purchase Order Item",
//                 fieldname
//             )
//         ) {
//             grid.update_docfield_property(
//                 fieldname,
//                 "read_only_depends_on",
//                 "eval:doc.blanket_order"
//             );
//         }
//     }
//
//     for (const fieldname of [
//         "item_code",
//         "blanket_order",
//         "uom",
//         "conversion_factor"
//     ]) {
//         if (
//             frappe.meta.get_docfield(
//                 "Purchase Order Item",
//                 fieldname
//             )
//         ) {
//             grid.update_docfield_property(
//                 fieldname,
//                 "read_only_depends_on",
//                 "eval:doc.custom_blanket_order_item"
//             );
//         }
//     }
//
//     frm.refresh_field("items");
// }
//
//
// // const bo_key = (bo, item) => `${bo}::${item}`;
//
// const bo_key = (bo, row_id) => `${bo}::${row_id}`;
//
//
// function resolve_bo_item(row, balances) {
//     let matches = balances.filter(
//         (b) =>
//             b.parent === row.blanket_order &&
//             b.item_code === row.item_code
//     );
//
//     if (row.custom_blanket_order_item) {
//         matches = matches.filter(
//             (b) => b.name === row.custom_blanket_order_item
//         );
//     } else if (
//         row.custom_reg_no &&
//         !(
//             matches.length === 1 &&
//             !matches[0].custom_reg_no
//         )
//     ) {
//         matches = matches.filter(
//             (b) => b.custom_reg_no === row.custom_reg_no
//         );
//     }
//
//     if (matches.length !== 1) {
//         frappe.throw(
//             __(
//                 "Row {0}: Cannot identify the Blanket Order row. " +
//                 "Create the PO from the Blanket Order.",
//                 [row.idx]
//             )
//         );
//     }
//
//     if (!row.custom_blanket_order_item) {
//         frappe.model.set_value(
//             row.doctype,
//             row.name,
//             "custom_blanket_order_item",
//             matches[0].name
//         );
//     }
//
//     return matches[0];
// }
//
// // Runs on every qty entry. Order: exceeded message -> confirmation -> set qty.
// async function check_blanket_order_qty_old(frm, cdt, cdn) {
// 	if (frm._bo_setting_qty) {
// 		return; // our own set_value below, not a user entry
// 	}
// 	const row = locals[cdt][cdn];
// 	if (!row || !row.blanket_order || !row.item_code) {
// 		if (row) remember_qty(frm, row);
// 		return;
// 	}
//
// 	const remaining = await get_bo_item_remaining(row.blanket_order, row.item_code);
// 	if (remaining === null) {
// 		remember_qty(frm, row); // item not on that Blanket Order; ERPNext validates
// 		return;
// 	}
//
// 	// What other rows of this PO already take for the same Blanket Order + item.
// 	const others = (frm.doc.items || [])
// 		.filter(
// 			(r) => r.name !== row.name && r.blanket_order === row.blanket_order && r.item_code === row.item_code
// 		)
// 		.reduce((sum, r) => sum + flt(r.qty), 0);
// 	const allowed = Math.max(flt(remaining) - others, 0);
// 	const entered = flt(row.qty);
// 	const key = bo_key(row.blanket_order, row.item_code);
// 	const esc = frappe.utils.escape_html;
//
// 	if (entered < allowed) {
// 		remember_qty(frm, row);
// 		return;
// 	}
//
// 	// 1. Over the remaining qty: validation message first.
// 	if (entered > allowed) {
// 		await show_qty_exceeded(
// 			__("Row {0}: Qty {1} is more than the remaining qty {2} of Blanket Order {3} for item {4}.", [
// 				row.idx,
// 				entered,
// 				allowed,
// 				`<b>${esc(row.blanket_order)}</b>`,
// 				`<b>${esc(row.item_code)}</b>`,
// 			])
// 		);
// 	}
//
// 	if (allowed <= 0) {
// 		await set_row_qty(frm, cdt, cdn, 0); // nothing left to order
// 		return;
// 	}
//
// 	// 2. Confirmation for using the full remaining qty.
// 	const ok = await confirm_dialog(
// 		__("Row {0}: Qty {1} uses all the remaining quantity of Blanket Order {2} for item {3}.", [
// 			row.idx,
// 			allowed,
// 			`<b>${esc(row.blanket_order)}</b>`,
// 			`<b>${esc(row.item_code)}</b>`,
// 		]) +
// 			"<br><br>" +
// 			__("Confirm?")
// 	);
//
// 	if (ok) {
// 		// 3. Yes: qty becomes the remaining qty and is remembered as confirmed.
// 		await set_row_qty(frm, cdt, cdn, allowed);
// 		frm._bo_confirmed = frm._bo_confirmed || {};
// 		frm._bo_confirmed[key] = allowed + others;
// 	} else {
// 		// No: previous qty, never above what is allowed.
// 		const previous = flt((frm._bo_qty_cache || {})[cdn]);
// 		await set_row_qty(frm, cdt, cdn, Math.min(previous, allowed));
// 	}
// }
//
// async function check_blanket_order_qty(frm, cdt, cdn) {
//     if (
//         frm._bo_setting_qty ||
//         frm.doc.docstatus !== 0
//     ) {
//         return;
//     }
//
//     const row = locals[cdt][cdn];
//
//     if (
//         !row ||
//         !row.blanket_order ||
//         !row.item_code
//     ) {
//         if (row) {
//             remember_qty(frm, row);
//         }
//
//         return;
//     }
//
//     const source_name = row.blanket_order;
//
//     const { message: balances = [] } = await frappe.call({
//         method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
//         args: {
//             blanket_orders: [source_name]
//         }
//     });
//
//     if (
//         !locals[cdt]?.[cdn] ||
//         row.blanket_order !== source_name
//     ) {
//         return;
//     }
//
//     const source = resolve_bo_item(row, balances);
//
//     const key = bo_key(
//         source_name,
//         source.name
//     );
//
//     const others = (frm.doc.items || [])
//         .filter(
//             (r) =>
//                 r.name !== row.name &&
//                 r.blanket_order === source_name &&
//                 r.item_code
//         )
//         .filter(
//             (r) =>
//                 resolve_bo_item(r, balances).name === source.name
//         )
//         .reduce(
//             (sum, r) => sum + flt(r.qty),
//             0
//         );
//
//     const allowed = Math.max(
//         flt(source.remaining_qty) - others,
//         0
//     );
//
//     const entered = flt(row.qty);
//
//     const esc = frappe.utils.escape_html;
//
//     if (entered < allowed) {
//         remember_qty(frm, row);
//         return;
//     }
//
//     if (entered > allowed) {
//         await show_qty_exceeded(
//             __(
//                 "Row {0}: Qty {1} is more than the remaining " +
//                 "qty {2} of Blanket Order {3} for item {4}.",
//                 [
//                     row.idx,
//                     entered,
//                     allowed,
//                     `<b>${esc(row.blanket_order)}</b>`,
//                     `<b>${esc(row.item_code)}</b>`
//                 ]
//             )
//         );
//     }
//
//     if (allowed <= 0) {
//         await set_row_qty(
//             frm,
//             cdt,
//             cdn,
//             0
//         );
//
//         return;
//     }
//
//     const ok = await confirm_dialog(
//         __(
//             "Row {0}: Qty {1} uses all the remaining quantity " +
//             "of Blanket Order {2} for item {3}.",
//             [
//                 row.idx,
//                 allowed,
//                 `<b>${esc(row.blanket_order)}</b>`,
//                 `<b>${esc(row.item_code)}</b>`
//             ]
//         ) +
//         "<br><br>" +
//         __("Confirm?")
//     );
//
//     if (ok) {
//         await set_row_qty(
//             frm,
//             cdt,
//             cdn,
//             allowed
//         );
//
//         frm._bo_confirmed = frm._bo_confirmed || {};
//
//         frm._bo_confirmed[key] = allowed + others;
//     } else {
//         const previous = flt(
//             (frm._bo_qty_cache || {})[cdn]
//         );
//
//         await set_row_qty(
//             frm,
//             cdt,
//             cdn,
//             Math.min(previous, allowed)
//         );
//     }
// }
//
//
// async function get_bo_item_remaining_old(blanket_order, item_code) {
// 	const { message: balances = [] } = await frappe.call({
// 		method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
// 		args: { blanket_orders: [blanket_order] },
// 	});
// 	const lines = balances.filter((b) => b.item_code === item_code);
// 	if (!lines.length) {
// 		return null;
// 	}
// 	return lines.reduce((sum, b) => sum + flt(b.qty) - flt(b.ordered_qty), 0);
// }
//
//
//
// async function set_row_qty(frm, cdt, cdn, qty) {
// 	frm._bo_setting_qty = true;
// 	try {
// 		await frappe.model.set_value(cdt, cdn, "qty", qty);
// 	} finally {
// 		frm._bo_setting_qty = false;
// 	}
// 	remember_qty(frm, locals[cdt][cdn]);
// 	frm.refresh_field("items");
// }
//
// // Resolves when the user closes the message.
// function show_qty_exceeded(message) {
// 	return new Promise((resolve) => {
// 		const d = new frappe.ui.Dialog({
// 			title: __("Quantity Exceeded"),
// 			indicator: "red",
// 			fields: [{ fieldtype: "HTML", fieldname: "msg", options: `<p>${message}</p>` }],
// 			primary_action_label: __("OK"),
// 			primary_action() {
// 				d.hide();
// 			},
// 		});
// 		d.onhide = () => resolve();
// 		d.show();
// 	});
// }
//
// // Resolves true on Yes, false on No or close.
// function confirm_dialog(message) {
// 	return new Promise((resolve) => {
// 		frappe.confirm(
// 			message,
// 			() => resolve(true),
// 			() => resolve(false)
// 		);
// 	});
// }
//
// function remember_qty(frm, row) {
// 	frm._bo_qty_cache = frm._bo_qty_cache || {};
// 	frm._bo_qty_cache[row.name] = row.qty;
// }
//
// function remember_row_qtys(frm) {
// 	(frm.doc.items || []).forEach((row) => remember_qty(frm, row));
// }
//
// // Blanket Order items this PO uses up fully and that are not yet confirmed
// // at this qty. only_key limits the check to one Blanket Order + item.
// async function get_full_blanket_usage_old(frm, only_key) {
// 	const rows = (frm.doc.items || []).filter((r) => r.blanket_order && r.item_code);
// 	if (!rows.length) {
// 		return [];
// 	}
//
// 	const { message: balances = [] } = await frappe.call({
// 		method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
// 		args: { blanket_orders: [...new Set(rows.map((r) => r.blanket_order))] },
// 	});
//
// 	const remaining = {};
// 	balances.forEach((b) => {
// 		remaining[bo_key(b.parent, b.item_code)] = flt(b.qty) - flt(b.ordered_qty);
// 	});
//
// 	// Same item on several rows against one Blanket Order: sum them.
// 	const used = {};
// 	rows.forEach((r) => {
// 		const k = bo_key(r.blanket_order, r.item_code);
// 		used[k] = (used[k] || 0) + flt(r.qty);
// 	});
//
// 	const confirmed = frm._bo_confirmed || {};
// 	return Object.keys(used)
// 		.filter((k) => !only_key || k === only_key)
// 		.filter((k) => remaining[k] > 0 && used[k] >= remaining[k])
// 		.filter((k) => confirmed[k] !== used[k])
// 		.map((k) => ({ key: k, used: used[k], remaining: remaining[k] }));
// }
//
//
// async function get_full_blanket_usage(frm, only_key) {
//     const rows = (frm.doc.items || []).filter(
//         (r) => r.blanket_order && r.item_code
//     );
//
//     if (!rows.length) {
//         return [];
//     }
//
//     const { message: balances = [] } = await frappe.call({
//         method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
//         args: {
//             blanket_orders: [
//                 ...new Set(
//                     rows.map((r) => r.blanket_order)
//                 )
//             ]
//         }
//     });
//
//     const remaining = {};
//     const sources = {};
//     const used = {};
//
//     balances.forEach((b) => {
//         const key = bo_key(
//             b.parent,
//             b.name
//         );
//
//         remaining[key] = flt(b.remaining_qty);
//         sources[key] = b;
//     });
//
//     rows.forEach((r) => {
//         const source = resolve_bo_item(
//             r,
//             balances
//         );
//
//         const key = bo_key(
//             r.blanket_order,
//             source.name
//         );
//
//         used[key] = (
//             used[key] || 0
//         ) + flt(r.qty);
//     });
//
//     for (const key of Object.keys(used)) {
//         if (used[key] - remaining[key] > 1e-8) {
//             const source = sources[key];
//
//             frappe.throw(
//                 __(
//                     "Blanket Order {0}, row {1}: " +
//                     "only {2} quantity remains.",
//                     [
//                         source.parent,
//                         source.idx,
//                         remaining[key]
//                     ]
//                 )
//             );
//         }
//     }
//
//     const confirmed = frm._bo_confirmed || {};
//
//     return Object.keys(used)
//         .filter(
//             (k) => !only_key || k === only_key
//         )
//         .filter(
//             (k) =>
//                 remaining[k] > 0 &&
//                 used[k] >= remaining[k]
//         )
//         .filter(
//             (k) => confirmed[k] !== used[k]
//         )
//         .map(
//             (k) => ({
//                 key: k,
//                 source: sources[k],
//                 used: used[k],
//                 remaining: remaining[k]
//             })
//         );
// }
//
//
// // Resolves true on Yes, false on No or close.
// function ask_full_blanket_usage_old(frm, full) {
// 	const lines = full
// 		.map(({ key, used, remaining }) => {
// 			const [bo, item] = key.split("::");
// 			return `<li><b>${frappe.utils.escape_html(item)}</b> (${frappe.utils.escape_html(bo)}): ${used} of ${remaining} remaining</li>`;
// 		})
// 		.join("");
//
// 	return new Promise((resolve) => {
// 		frappe.confirm(
// 			__("You are using all the remaining quantity of the Blanket Order for:") +
// 				`<ul>${lines}</ul>` +
// 				__("Confirm?"),
// 			() => {
// 				frm._bo_confirmed = frm._bo_confirmed || {};
// 				full.forEach((f) => (frm._bo_confirmed[f.key] = f.used));
// 				resolve(true);
// 			},
// 			() => resolve(false)
// 		);
// 	});
// }
//
// function ask_full_blanket_usage(frm, full) {
//     const lines = full.map(
//         ({ source, used, remaining }) => {
//             const esc = frappe.utils.escape_html;
//
//             const reg = source.custom_reg_no
//                 ? ` — ${esc(source.custom_reg_no)}`
//                 : "";
//
//             return `
//                 <li>
//                     <b>${esc(source.item_code)}</b>
//                     (${esc(source.parent)}, row ${source.idx}${reg}):
//                     ${used} of ${remaining} remaining
//                 </li>
//             `;
//         }
//     ).join("");
//
//     return new Promise((resolve) => {
//         frappe.confirm(
//             __(
//                 "You are using all the remaining quantity " +
//                 "of the Blanket Order for:"
//             ) +
//             `<ul>${lines}</ul>` +
//             __("Confirm?"),
//
//             () => {
//                 frm._bo_confirmed =
//                     frm._bo_confirmed || {};
//
//                 full.forEach((f) => {
//                     frm._bo_confirmed[f.key] = f.used;
//                 });
//
//                 resolve(true);
//             },
//
//             () => resolve(false)
//         );
//     });
// }
//
//
// // Hiring PO (row traces to a Hiring Vendor Contract, directly or via its Blanket Order):
// // Create > Equipment Timesheet / Hiring Receipt.
// function add_hiring_buttons(frm) {
// 	if (frm.doc.docstatus !== 1 || frm.doc.status === "Closed") {
// 		return;
// 	}
// 	if (!(frm.doc.items || []).some((r) => r.blanket_order || r.custom_vendor_contract)) {
// 		return;
// 	}
// 	frappe
// 		.xcall("oerp_custom.overrides.equipment_timesheet.is_hiring_po", { purchase_order: frm.doc.name })
// 		.then((is_hiring) => {
// 			if (!is_hiring) {
// 				return;
// 			}
// 			frm.add_custom_button(
// 				__("Equipment Timesheet"),
// 				() =>
// 					frappe.model.open_mapped_doc({
// 						method: "oerp_custom.overrides.equipment_timesheet.make_equipment_timesheet_from_po",
// 						frm: frm,
// 					}),
// 				__("Create")
// 			);
// 			frm.add_custom_button(
// 				__("Hiring Receipt"),
// 				() =>
// 					frappe.model.open_mapped_doc({
// 						method: "oerp_custom.overrides.equipment_timesheet.make_hiring_receipt_from_po",
// 						frm: frm,
// 					}),
// 				__("Create")
// 			);
// 		});
// }
//
// // Additional Details: the Vendor Contract's terms (WHT, Training Levy, PBG / ABG, Volume Discount,
// // LD, Payment Terms, Incoterm, Delivery Location) are shown on a draft PO as soon as its lines
// // carry a contract, so PBG / ABG can be attached before the first save. The server copies them
// // again on every save (oerp_custom.overrides.po_contract_terms).
// function po_contract_of(frm) {
// 	const row = (frm.doc.items || []).find((r) => r.custom_vendor_contract);
// 	return row ? row.custom_vendor_contract : null;
// }
//
// function load_po_contract_terms(frm) {
// 	if (frm.doc.docstatus !== 0 || !frm.fields_dict.custom_contract_ref) return;
// 	const contract = po_contract_of(frm);
// 	if (!contract || (contract === frm.doc.custom_contract_ref && !frm.is_new())) return;
// 	frappe.call({
// 		method: "oerp_custom.overrides.po_contract_terms.get_contract_terms",
// 		args: { vendor_contract: contract },
// 		callback: ({ message }) => {
// 			if (!message || po_contract_of(frm) !== contract) return;
// 			const values = Object.assign({}, message);
// 			const service = frm.doc.purchase_type === "Service" || ["Service", "Hiring"].includes(values.service_type);
// 			delete values.service_type;
// 			if (service) values.incoterm = null;
// 			const changed = Object.keys(values).filter((k) => frm.fields_dict[k] && (frm.doc[k] || null) !== (values[k] || null));
// 			if (changed.length) {
// 				frm.set_value(Object.fromEntries(changed.map((k) => [k, values[k]])));
// 			}
// 		},
// 	});
// }
//
// frappe.ui.form.on("Purchase Order", {
// 	refresh(frm) {
// 		load_po_contract_terms(frm);
// 	},
// 	purchase_type(frm) {
// 		if (frm.doc.purchase_type === "Service" && frm.doc.incoterm) frm.set_value("incoterm", null);
// 	},
// });
//
// frappe.ui.form.on("Purchase Order Item", {
// 	custom_vendor_contract(frm) {
// 		load_po_contract_terms(frm);
// 	},
// });

//30th Dec

// Purchase Order form.
//
// Vendor Contract on item rows
// ----------------------------
// Each Purchase Order Item row carries its own Vendor Contract link. Its
// dropdown is narrowed twice: to the header's supplier, and to contracts that
// actually list that row's item. When exactly one contract covers the item it
// is filled in automatically; when several do, the row is left blank and the
// (already filtered) dropdown is the pick list.
//
// Whenever a row gets a contract (auto-resolved or picked manually) that
// contract's rate for this item is pulled in too. The auto-resolve path gets
// the rate for free from get_contract_item_details; a manual pick from the
// dropdown triggers a small follow-up call via get_contract_item_rate.
//
// The reverse also holds: whenever a row ends up WITHOUT a contract (cleared
// by hand, or resolve_row_contract finding none, or several left for the
// user to pick) the rate is reset to that row's own price_list_rate, so it
// never keeps a stale contract rate that no longer applies.
//
// Rows that come from a Blanket Order are exempt from all rate changes above:
// their rate is fixed by the Blanket Order (see "Blanket Order" below).
//
// This is not tied to purchase_type - it applies to every Purchase Order.
// Both conditions are re-checked server-side in
// oerp_custom.overrides.purchase_order, since the API and Data Import never
// touch this file.
//
// Naming series
// -------------
// Service POs use PUR-SER-.YYYY.-.####, Contract POs PUR-CON-.YYYY.-.####; everything else keeps the standard
// PUR-ORD-.YYYY.- default. A PO made from a Blanket Order gets "BLR-" in
// front of its final name on the server (purchase_order.prefix_blanket_order_po_name),
// not in the series. The same mapping is enforced server-side in
// oerp_custom.overrides.service_naming.apply_po_naming, and a PO created from
// a service Material Request arrives with type, service type and series
// already set by the make_purchase_order override.
//
// When items are pulled in via "Get Items From" a Material Request (rather
// than mapped from a Supplier Quotation), nothing fires purchase_type
// manually - so set_service_type_from_items below detects a service Material
// Request from the row's link and sets purchase_type itself, which then
// drives naming_series through the same handler.
//
// Blanket Order
// -------------
// - purchase_type is taken from the Blanket Order's service_type (server:
//   oerp_custom.overrides.purchase_order.make_purchase_order_from_blanket_order;
//   set_purchase_type_from_blanket_order re-syncs here so the series handler fires).
// - Rate and Item Tax Template are read-only on Blanket Order rows, via
//   read_only_depends_on on the grid columns. Item Tax Template is the Blanket
//   Order row's custom_item_tax_template, set on the server (server re-check:
//   oerp_custom.overrides.purchase_order.validate_blanket_order_rate).
// - Qty entry on a Blanket Order row:
//     qty < remaining  -> accepted, no dialog
//     qty > remaining  -> "Quantity Exceeded" message first, then the
//                         confirmation below
//     qty = remaining  -> confirmation: "uses all remaining qty, confirm?"
//   Yes sets the row qty to the remaining qty; No puts the previous qty back.
//   "Remaining" is the Blanket Order's qty - ordered_qty, minus what other
//   rows of this PO already take for the same Blanket Order + item.
// - Save re-checks rows that were never typed (prefilled from the Blanket
//   Order with the full remaining qty) and not yet confirmed.

const PO_SERIES_BY_TYPE = {
	Contract: "PUR-CON-.YYYY.-.####",
	Service: "PUR-SER-.YYYY.-.####",
};
const PO_DEFAULT_SERIES = "PUR-ORD-.YYYY.-";
// Series for this PO by purchase_type. The BLR- prefix for Blanket Order POs
// is added to the final name on the server, not here.
function po_series(frm) {
	return PO_SERIES_BY_TYPE[frm.doc.purchase_type] || PO_DEFAULT_SERIES;
}

// Blanket Order service_type -> Purchase Order purchase_type.
// Keep in sync with BO_TO_PO_TYPE in overrides/purchase_order.py
// const BO_TO_PO_TYPE = {
// 	Material: "Material",
// 	Service: "Service",
// 	Hiring: "Hiring",
// 	Assets: "Assets",
// };

const BO_TO_PO_TYPE = {
    Material: "Material",
    Service: "Service",
    Hiring: "Service",
    Assets: "Asset",
    Asset: "Asset",
};

frappe.ui.form.on("Purchase Order", {
	onload(frm) {
		lock_blanket_order_rates(frm);
	},

	refresh(frm) {
		set_contract_query(frm);
		set_service_type_from_items(frm);
		set_purchase_type_from_blanket_order(frm);
		lock_blanket_order_rates(frm);
		hide_material_request_and_product_bundle_for_non_system_managers(frm);
		remember_row_qtys(frm);
		add_hiring_buttons(frm);
	},

	items_add(frm) {
		set_service_type_from_items(frm);
	},

	// async before_save(frm) {
	// 	// Safety net: rows prefilled from the Blanket Order were never typed.
	// 	const full = await get_full_blanket_usage(frm);
	// 	if (full.length && !(await ask_full_blanket_usage(frm, full))) {
	// 		frappe.validated = false; // stops the save
	// 	}
	// },

    async before_save(frm) {
        if (frm.doc.docstatus !== 0) {
            return;
        }

        const full = await get_full_blanket_usage(frm);

        if (
            full.length &&
            !(await ask_full_blanket_usage(frm, full))
        ) {
            frappe.validated = false;
        }
    },

	purchase_type(frm) {
		if (!frm.is_new()) {
			// The document is already numbered; the server will warn if the
			// series no longer matches. Do not fight the name here.
			return;
		}
		frm.set_value("naming_series", po_series(frm));
		if (frm.doc.purchase_type !== "Service" && frm.doc.custom_service_type) {
			frm.set_value("custom_service_type", null);
		}
	},

	supplier(frm) {
		// Every row's contract belonged to the previous supplier.
		refresh_row_contracts(frm);
	},
});

frappe.ui.form.on("Purchase Order Item", {
	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];

		// The contract already on the row was resolved for the previous item
		// and may not cover the new one - drop it before re-resolving.
		if (row.custom_vendor_contract) {
			frappe.model.set_value(cdt, cdn, "custom_vendor_contract", null);
		}

		resolve_row_contract(frm, cdt, cdn);
	},

	custom_vendor_contract(frm, cdt, cdn) {
		// Only needed for a manual pick from the dropdown - the auto-resolve
		// path in resolve_row_contract already sets the rate directly.
		if (frm._skip_contract_rate_fetch) {
			return;
		}

		const row = locals[cdt][cdn];
		if (is_direct_sq_comparison_row(row)) {
			if (row.custom_vendor_contract) {
				frappe.model.set_value(cdt, cdn, "custom_vendor_contract", null);
				frappe.msgprint(__("A direct SQ Comparison Purchase Order cannot reference a Vendor Contract."));
			}
			return;
		}
		if (row.custom_vendor_contract) {
			fetch_contract_rate(frm, cdt, cdn);
		} else {
			// Contract was cleared - the rate must not stay pinned to a
			// contract that no longer applies to this row.
			reset_rate_to_price_list(frm, cdt, cdn);
		}
	},

	blanket_order(frm) {
		lock_blanket_order_rates(frm);
		set_purchase_type_from_blanket_order(frm);
	},

	qty(frm, cdt, cdn) {
		return check_blanket_order_qty(frm, cdt, cdn);
	},
});

// Under "Get Items From", "Material Request" and "Product Bundle" are
// System Manager only, by request; "Supplier Quotation" in the same group
// stays visible to everyone. Under "Tools", "Update Rate as per Last
// Purchase" and "Link to Material Request" are System Manager only too,
// same request. Runs after core's own refresh handler has already built
// both groups (this app's doctype_js loads after erpnext's, per apps.txt
// order), so the buttons already exist to remove.
function hide_material_request_and_product_bundle_for_non_system_managers(frm) {
	if (frappe.user.has_role("System Manager")) return;

	frm.remove_custom_button("Material Request", "Get Items From");
	frm.remove_custom_button("Product Bundle", "Get Items From");
	frm.remove_custom_button("Update Rate as per Last Purchase", "Tools");
	frm.remove_custom_button("Link to Material Request", "Tools");
}

function is_direct_sq_comparison_row(row) {
	return row && row.supplier_quotation_item && row.custom_request_for_quotation && !row.blanket_order;
}

function resolve_row_contract(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row || !row.item_code || !frm.doc.supplier || is_direct_sq_comparison_row(row)) {
		return;
	}

	frappe.call({
		method: "oerp_custom.queries.get_contract_item_details",
		args: { vendor: frm.doc.supplier, item: row.item_code },
		callback(r) {
			const data = r.message || {};

			if (data.contract) {
				// Guard flag so the custom_vendor_contract trigger below
				// doesn't fire a redundant get_contract_item_rate call -
				// we already have the rate right here.
				frm._skip_contract_rate_fetch = true;
				frappe.model.set_value(cdt, cdn, "custom_vendor_contract", data.contract);
				frm._skip_contract_rate_fetch = false;

				// Blanket Order rows keep the Blanket Order rate.
				if (data.rate !== undefined && data.rate !== null && !row.blanket_order) {
					frappe.model.set_value(cdt, cdn, "rate", data.rate);
				}
			} else if (data.contract_count > 1) {
				// Left blank on purpose - the dropdown on this row is already
				// filtered down to these, so the pick is a short one.
				frappe.show_alert({
					message: __("Row {0}: {1} contracts cover {2} - pick one.", [
						row.idx,
						data.contract_count,
						row.item_code,
					]),
					indicator: "orange",
				});
			}
			// contract_count === 0 or ambiguous (>1): no contract applies to
			// this row (yet), so the rate must not be left over from a
			// previous contract or a previous item/supplier.
			if (!data.contract) {
				reset_rate_to_price_list(frm, cdt, cdn);
			}
		},
	});
}

function reset_rate_to_price_list(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	// Blanket Order rows keep the Blanket Order rate.
	if (!row || row.blanket_order || is_direct_sq_comparison_row(row)) {
		return;
	}
	frappe.model.set_value(cdt, cdn, "rate", row.price_list_rate || 0);
}

function fetch_contract_rate(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	// Blanket Order rows keep the Blanket Order rate.
	if (!row || !row.custom_vendor_contract || !row.item_code || row.blanket_order || is_direct_sq_comparison_row(row)) {
		return;
	}

	frappe.call({
		method: "oerp_custom.queries.get_contract_item_rate",
		args: { contract: row.custom_vendor_contract, item: row.item_code },
		callback(r) {
			const rate = r.message;
			if (rate !== undefined && rate !== null) {
				frappe.model.set_value(cdt, cdn, "rate", rate);
			}
		},
	});
}

function refresh_row_contracts(frm) {
	(frm.doc.items || []).forEach((row) => {
		if (row.custom_vendor_contract) {
			frappe.model.set_value(row.doctype, row.name, "custom_vendor_contract", null);
		}
		resolve_row_contract(frm, row.doctype, row.name);
	});
}

function set_contract_query(frm) {
	// This supplier's live contracts that list this row's item.
	frm.set_query("custom_vendor_contract", "items", (doc, cdt, cdn) => {
		const row = locals[cdt][cdn] || {};
		return {
			query: "oerp_custom.queries.vendor_contracts",
			filters: {
				vendor: doc.supplier,
				item: row.item_code,
			},
		};
	});
}

function set_service_type_from_items(frm) {
	// Only worth doing on a not-yet-named document - an existing PO's
	// purchase_type/series shouldn't be rewritten just because it refreshed.
	if (!frm.is_new()) {
		return;
	}

	const row = (frm.doc.items || []).find((r) => r.material_request);
	if (!row || !row.material_request) {
		return;
	}

	frappe.db
		.get_value("Material Request", row.material_request, [
			"custom_service_type",
			"custom_by_service_",
		])
		.then((r) => {
			const data = r.message || {};

			if (data.custom_service_type && !frm.doc.custom_service_type) {
				frm.set_value("custom_service_type", data.custom_service_type);
			}

			// If the source Material Request was a service request, mirror
			// that here - setting purchase_type triggers the handler above,
			// which applies the matching naming_series in one place.
			if (data.custom_by_service_ && frm.doc.purchase_type !== "Service") {
				frm.set_value("purchase_type", "Service");
			} else if (PO_SERIES_BY_TYPE[frm.doc.purchase_type]) {
				// purchase_type already matches or was independently set -
				// just make sure naming_series agrees with it.
				frm.set_value("naming_series", po_series(frm));
			}
		});
}

// ---------------------------------------------------------------------------
// Blanket Order
// ---------------------------------------------------------------------------

function set_purchase_type_from_blanket_order(frm) {
	// Once per new document; an existing PO's type/series stays as numbered.
	if (!frm.is_new() || frm._bo_type_synced) {
		return;
	}
	const row = (frm.doc.items || []).find((r) => r.blanket_order);
	if (!row) {
		return;
	}
	frm._bo_type_synced = true;

	frappe.db.get_value("Blanket Order", row.blanket_order, "custom_contract_service_type").then((r) => {
		const service_type = (r.message || {}).custom_contract_service_type;
		const purchase_type = BO_TO_PO_TYPE[service_type];
		const df = frappe.meta.get_docfield("Purchase Order", "purchase_type");
		const allowed = ((df && df.options) || "").split("\n");

		if (purchase_type && allowed.includes(purchase_type) && frm.doc.purchase_type !== purchase_type) {
			frm.set_value("purchase_type", purchase_type); // fires the series handler
		} else {
			// Server already set purchase_type; align naming_series with it.
			frm.trigger("purchase_type");
		}
	});
}

// function lock_blanket_order_rates_old(frm) {
// 	// Evaluated per row by the grid, both inline and in the row editor.
// 	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
// 	if (!grid) {
// 		return;
// 	}
// 	// Rate and Price List Rate come from the Blanket Order; discount/margin would change the rate.
// 	[
// 		"rate",
// 		"price_list_rate",
// 		"discount_percentage",
// 		"discount_amount",
// 		"margin_type",
// 		"margin_rate_or_amount",
// 	].forEach((field) => grid.update_docfield_property(field, "read_only_depends_on", "eval:doc.blanket_order"));
// 	// VAT comes from the Blanket Order row (server: apply_blanket_order_item_tax).
// 	grid.update_docfield_property("item_tax_template", "read_only_depends_on", "eval:doc.blanket_order");
// 	frm.refresh_field("items");
// }

function lock_blanket_order_rates_old(frm) {
    const grid = frm.fields_dict.items &&
        frm.fields_dict.items.grid;

    if (!grid) {
        return;
    }

    const fields = [
        "price_list_rate",
        "rate",
        "discount_percentage",
        "discount_amount",
        "margin_type",
        "margin_rate_or_amount",
        "item_tax_template",
        "vat_code"
    ];

    for (const fieldname of fields) {
        if (
            frappe.meta.get_docfield(
                "Purchase Order Item",
                fieldname
            )
        ) {
            grid.update_docfield_property(
                fieldname,
                "read_only_depends_on",
                "eval:doc.blanket_order"
            );
        }
    }

    frm.refresh_field("items");
}


function lock_blanket_order_rates(frm) {
    const grid = frm.fields_dict.items &&
        frm.fields_dict.items.grid;

    if (!grid) {
        return;
    }

    const fields = [
        "price_list_rate",
        "rate",
        "discount_percentage",
        "discount_amount",
        "margin_type",
        "margin_rate_or_amount",
        "item_tax_template",
        "vat_code"
    ];

    for (const fieldname of fields) {
        if (
            frappe.meta.get_docfield(
                "Purchase Order Item",
                fieldname
            )
        ) {
            grid.update_docfield_property(
                fieldname,
                "read_only_depends_on",
                "eval:doc.blanket_order"
            );
        }
    }

    for (const fieldname of [
        "item_code",
        "blanket_order",
        "uom",
        "conversion_factor"
    ]) {
        if (
            frappe.meta.get_docfield(
                "Purchase Order Item",
                fieldname
            )
        ) {
            grid.update_docfield_property(
                fieldname,
                "read_only_depends_on",
                "eval:doc.custom_blanket_order_item"
            );
        }
    }

    frm.refresh_field("items");
}


// const bo_key = (bo, item) => `${bo}::${item}`;

const bo_key = (bo, row_id) => `${bo}::${row_id}`;


function resolve_bo_item(row, balances) {
    let matches = balances.filter(
        (b) =>
            b.parent === row.blanket_order &&
            b.item_code === row.item_code
    );

    if (row.custom_blanket_order_item) {
        matches = matches.filter(
            (b) => b.name === row.custom_blanket_order_item
        );
    } else if (
        row.custom_reg_no &&
        !(
            matches.length === 1 &&
            !matches[0].custom_reg_no
        )
    ) {
        matches = matches.filter(
            (b) => b.custom_reg_no === row.custom_reg_no
        );
    }

    if (matches.length !== 1) {
        frappe.throw(
            __(
                "Row {0}: Cannot identify the Blanket Order row. " +
                "Create the PO from the Blanket Order.",
                [row.idx]
            )
        );
    }

    if (!row.custom_blanket_order_item) {
        frappe.model.set_value(
            row.doctype,
            row.name,
            "custom_blanket_order_item",
            matches[0].name
        );
    }

    return matches[0];
}

// Runs on every qty entry. Order: exceeded message -> confirmation -> set qty.
async function check_blanket_order_qty_old(frm, cdt, cdn) {
	if (frm._bo_setting_qty) {
		return; // our own set_value below, not a user entry
	}
	const row = locals[cdt][cdn];
	if (!row || !row.blanket_order || !row.item_code) {
		if (row) remember_qty(frm, row);
		return;
	}

	const remaining = await get_bo_item_remaining(row.blanket_order, row.item_code);
	if (remaining === null) {
		remember_qty(frm, row); // item not on that Blanket Order; ERPNext validates
		return;
	}

	// What other rows of this PO already take for the same Blanket Order + item.
	const others = (frm.doc.items || [])
		.filter(
			(r) => r.name !== row.name && r.blanket_order === row.blanket_order && r.item_code === row.item_code
		)
		.reduce((sum, r) => sum + flt(r.qty), 0);
	const allowed = Math.max(flt(remaining) - others, 0);
	const entered = flt(row.qty);
	const key = bo_key(row.blanket_order, row.item_code);
	const esc = frappe.utils.escape_html;

	if (entered < allowed) {
		remember_qty(frm, row);
		return;
	}

	// 1. Over the remaining qty: validation message first.
	if (entered > allowed) {
		await show_qty_exceeded(
			__("Row {0}: Qty {1} is more than the remaining qty {2} of Blanket Order {3} for item {4}.", [
				row.idx,
				entered,
				allowed,
				`<b>${esc(row.blanket_order)}</b>`,
				`<b>${esc(row.item_code)}</b>`,
			])
		);
	}

	if (allowed <= 0) {
		await set_row_qty(frm, cdt, cdn, 0); // nothing left to order
		return;
	}

	// 2. Confirmation for using the full remaining qty.
	const ok = await confirm_dialog(
		__("Row {0}: Qty {1} uses all the remaining quantity of Blanket Order {2} for item {3}.", [
			row.idx,
			allowed,
			`<b>${esc(row.blanket_order)}</b>`,
			`<b>${esc(row.item_code)}</b>`,
		]) +
			"<br><br>" +
			__("Confirm?")
	);

	if (ok) {
		// 3. Yes: qty becomes the remaining qty and is remembered as confirmed.
		await set_row_qty(frm, cdt, cdn, allowed);
		frm._bo_confirmed = frm._bo_confirmed || {};
		frm._bo_confirmed[key] = allowed + others;
	} else {
		// No: previous qty, never above what is allowed.
		const previous = flt((frm._bo_qty_cache || {})[cdn]);
		await set_row_qty(frm, cdt, cdn, Math.min(previous, allowed));
	}
}

async function check_blanket_order_qty(frm, cdt, cdn) {
    if (
        frm._bo_setting_qty ||
        frm.doc.docstatus !== 0
    ) {
        return;
    }

    const row = locals[cdt][cdn];

    if (
        !row ||
        !row.blanket_order ||
        !row.item_code
    ) {
        if (row) {
            remember_qty(frm, row);
        }

        return;
    }

    const source_name = row.blanket_order;

    const { message: balances = [] } = await frappe.call({
        method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
        args: {
            blanket_orders: [source_name]
        }
    });

    if (
        !locals[cdt]?.[cdn] ||
        row.blanket_order !== source_name
    ) {
        return;
    }

    const source = resolve_bo_item(row, balances);

    const key = bo_key(
        source_name,
        source.name
    );

    const others = (frm.doc.items || [])
        .filter(
            (r) =>
                r.name !== row.name &&
                r.blanket_order === source_name &&
                r.item_code
        )
        .filter(
            (r) =>
                resolve_bo_item(r, balances).name === source.name
        )
        .reduce(
            (sum, r) => sum + flt(r.qty),
            0
        );

    const allowed = Math.max(
        flt(source.remaining_qty) - others,
        0
    );

    const entered = flt(row.qty);

    const esc = frappe.utils.escape_html;

    if (entered < allowed) {
        remember_qty(frm, row);
        return;
    }

    if (entered > allowed) {
        await show_qty_exceeded(
            __(
                "Row {0}: Qty {1} is more than the remaining " +
                "qty {2} of Blanket Order {3} for item {4}.",
                [
                    row.idx,
                    entered,
                    allowed,
                    `<b>${esc(row.blanket_order)}</b>`,
                    `<b>${esc(row.item_code)}</b>`
                ]
            )
        );
    }

    if (allowed <= 0) {
        await set_row_qty(
            frm,
            cdt,
            cdn,
            0
        );

        return;
    }

    const ok = await confirm_dialog(
        __(
            "Row {0}: Qty {1} uses all the remaining quantity " +
            "of Blanket Order {2} for item {3}.",
            [
                row.idx,
                allowed,
                `<b>${esc(row.blanket_order)}</b>`,
                `<b>${esc(row.item_code)}</b>`
            ]
        ) +
        "<br><br>" +
        __("Confirm?")
    );

    if (ok) {
        await set_row_qty(
            frm,
            cdt,
            cdn,
            allowed
        );

        frm._bo_confirmed = frm._bo_confirmed || {};

        frm._bo_confirmed[key] = allowed + others;
    } else {
        const previous = flt(
            (frm._bo_qty_cache || {})[cdn]
        );

        await set_row_qty(
            frm,
            cdt,
            cdn,
            Math.min(previous, allowed)
        );
    }
}


async function get_bo_item_remaining_old(blanket_order, item_code) {
	const { message: balances = [] } = await frappe.call({
		method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
		args: { blanket_orders: [blanket_order] },
	});
	const lines = balances.filter((b) => b.item_code === item_code);
	if (!lines.length) {
		return null;
	}
	return lines.reduce((sum, b) => sum + flt(b.qty) - flt(b.ordered_qty), 0);
}



async function set_row_qty(frm, cdt, cdn, qty) {
	frm._bo_setting_qty = true;
	try {
		await frappe.model.set_value(cdt, cdn, "qty", qty);
	} finally {
		frm._bo_setting_qty = false;
	}
	remember_qty(frm, locals[cdt][cdn]);
	frm.refresh_field("items");
}

// Resolves when the user closes the message.
function show_qty_exceeded(message) {
	return new Promise((resolve) => {
		const d = new frappe.ui.Dialog({
			title: __("Quantity Exceeded"),
			indicator: "red",
			fields: [{ fieldtype: "HTML", fieldname: "msg", options: `<p>${message}</p>` }],
			primary_action_label: __("OK"),
			primary_action() {
				d.hide();
			},
		});
		d.onhide = () => resolve();
		d.show();
	});
}

// Resolves true on Yes, false on No or close.
function confirm_dialog(message) {
	return new Promise((resolve) => {
		frappe.confirm(
			message,
			() => resolve(true),
			() => resolve(false)
		);
	});
}

function remember_qty(frm, row) {
	frm._bo_qty_cache = frm._bo_qty_cache || {};
	frm._bo_qty_cache[row.name] = row.qty;
}

function remember_row_qtys(frm) {
	(frm.doc.items || []).forEach((row) => remember_qty(frm, row));
}

// Blanket Order items this PO uses up fully and that are not yet confirmed
// at this qty. only_key limits the check to one Blanket Order + item.
async function get_full_blanket_usage_old(frm, only_key) {
	const rows = (frm.doc.items || []).filter((r) => r.blanket_order && r.item_code);
	if (!rows.length) {
		return [];
	}

	const { message: balances = [] } = await frappe.call({
		method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
		args: { blanket_orders: [...new Set(rows.map((r) => r.blanket_order))] },
	});

	const remaining = {};
	balances.forEach((b) => {
		remaining[bo_key(b.parent, b.item_code)] = flt(b.qty) - flt(b.ordered_qty);
	});

	// Same item on several rows against one Blanket Order: sum them.
	const used = {};
	rows.forEach((r) => {
		const k = bo_key(r.blanket_order, r.item_code);
		used[k] = (used[k] || 0) + flt(r.qty);
	});

	const confirmed = frm._bo_confirmed || {};
	return Object.keys(used)
		.filter((k) => !only_key || k === only_key)
		.filter((k) => remaining[k] > 0 && used[k] >= remaining[k])
		.filter((k) => confirmed[k] !== used[k])
		.map((k) => ({ key: k, used: used[k], remaining: remaining[k] }));
}


async function get_full_blanket_usage(frm, only_key) {
    const rows = (frm.doc.items || []).filter(
        (r) => r.blanket_order && r.item_code
    );

    if (!rows.length) {
        return [];
    }

    const { message: balances = [] } = await frappe.call({
        method: "oerp_custom.overrides.purchase_order.get_blanket_order_balances",
        args: {
            blanket_orders: [
                ...new Set(
                    rows.map((r) => r.blanket_order)
                )
            ]
        }
    });

    const remaining = {};
    const sources = {};
    const used = {};

    balances.forEach((b) => {
        const key = bo_key(
            b.parent,
            b.name
        );

        remaining[key] = flt(b.remaining_qty);
        sources[key] = b;
    });

    rows.forEach((r) => {
        const source = resolve_bo_item(
            r,
            balances
        );

        const key = bo_key(
            r.blanket_order,
            source.name
        );

        used[key] = (
            used[key] || 0
        ) + flt(r.qty);
    });

    for (const key of Object.keys(used)) {
        if (used[key] - remaining[key] > 1e-8) {
            const source = sources[key];

            frappe.throw(
                __(
                    "Blanket Order {0}, row {1}: " +
                    "only {2} quantity remains.",
                    [
                        source.parent,
                        source.idx,
                        remaining[key]
                    ]
                )
            );
        }
    }

    const confirmed = frm._bo_confirmed || {};

    return Object.keys(used)
        .filter(
            (k) => !only_key || k === only_key
        )
        .filter(
            (k) =>
                remaining[k] > 0 &&
                used[k] >= remaining[k]
        )
        .filter(
            (k) => confirmed[k] !== used[k]
        )
        .map(
            (k) => ({
                key: k,
                source: sources[k],
                used: used[k],
                remaining: remaining[k]
            })
        );
}


// Resolves true on Yes, false on No or close.
function ask_full_blanket_usage_old(frm, full) {
	const lines = full
		.map(({ key, used, remaining }) => {
			const [bo, item] = key.split("::");
			return `<li><b>${frappe.utils.escape_html(item)}</b> (${frappe.utils.escape_html(bo)}): ${used} of ${remaining} remaining</li>`;
		})
		.join("");

	return new Promise((resolve) => {
		frappe.confirm(
			__("You are using all the remaining quantity of the Blanket Order for:") +
				`<ul>${lines}</ul>` +
				__("Confirm?"),
			() => {
				frm._bo_confirmed = frm._bo_confirmed || {};
				full.forEach((f) => (frm._bo_confirmed[f.key] = f.used));
				resolve(true);
			},
			() => resolve(false)
		);
	});
}

function ask_full_blanket_usage(frm, full) {
    const lines = full.map(
        ({ source, used, remaining }) => {
            const esc = frappe.utils.escape_html;

            const reg = source.custom_reg_no
                ? ` — ${esc(source.custom_reg_no)}`
                : "";

            return `
                <li>
                    <b>${esc(source.item_code)}</b>
                    (${esc(source.parent)}, row ${source.idx}${reg}):
                    ${used} of ${remaining} remaining
                </li>
            `;
        }
    ).join("");

    return new Promise((resolve) => {
        frappe.confirm(
            __(
                "You are using all the remaining quantity " +
                "of the Blanket Order for:"
            ) +
            `<ul>${lines}</ul>` +
            __("Confirm?"),

            () => {
                frm._bo_confirmed =
                    frm._bo_confirmed || {};

                full.forEach((f) => {
                    frm._bo_confirmed[f.key] = f.used;
                });

                resolve(true);
            },

            () => resolve(false)
        );
    });
}


// Hiring PO (row traces to a Hiring Vendor Contract, directly or via its Blanket Order):
// Create > Equipment Timesheet / Hiring Receipt.
function add_hiring_buttons(frm) {
	if (frm.doc.docstatus !== 1 || frm.doc.status === "Closed") {
		return;
	}
	if (!(frm.doc.items || []).some((r) => r.blanket_order || r.custom_vendor_contract)) {
		return;
	}
	frappe
		.xcall("oerp_custom.overrides.equipment_timesheet.is_hiring_po", { purchase_order: frm.doc.name })
		.then((is_hiring) => {
			if (!is_hiring) {
				return;
			}
			frm.add_custom_button(
				__("Equipment Timesheet"),
				() =>
					frappe.model.open_mapped_doc({
						method: "oerp_custom.overrides.equipment_timesheet.make_equipment_timesheet_from_po",
						frm: frm,
					}),
				__("Create")
			);
			frm.add_custom_button(
				__("Hiring Receipt"),
				() =>
					frappe.model.open_mapped_doc({
						method: "oerp_custom.overrides.equipment_timesheet.make_hiring_receipt_from_po",
						frm: frm,
					}),
				__("Create")
			);
		});
}

// Additional Details: the Vendor Contract's terms (WHT, Training Levy, PBG / ABG, Volume Discount,
// LD, Payment Terms, Incoterm, Delivery Location) are shown on a draft PO as soon as its lines
// carry a contract, so PBG / ABG can be attached before the first save. The server copies them
// again on every save (oerp_custom.overrides.po_contract_terms).
function po_contract_of(frm) {
	const row = (frm.doc.items || []).find((r) => r.custom_vendor_contract);
	return row ? row.custom_vendor_contract : null;
}

function load_po_contract_terms(frm) {
	if (frm.doc.docstatus !== 0 || !frm.fields_dict.custom_contract_ref) return;
	const contract = po_contract_of(frm);
	if (!contract || (contract === frm.doc.custom_contract_ref && !frm.is_new())) return;
	frappe.call({
		method: "oerp_custom.overrides.po_contract_terms.get_contract_terms",
		args: { vendor_contract: contract },
		callback: ({ message }) => {
			if (!message || po_contract_of(frm) !== contract) return;
			const values = Object.assign({}, message);
			const service = frm.doc.purchase_type === "Service" || ["Service", "Hiring"].includes(values.service_type);
			delete values.service_type;
			if (service) values.incoterm = null;
			const changed = Object.keys(values).filter((k) => frm.fields_dict[k] && (frm.doc[k] || null) !== (values[k] || null));
			if (changed.length) {
				frm.set_value(Object.fromEntries(changed.map((k) => [k, values[k]])));
			}
		},
	});
}

frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		load_po_contract_terms(frm);
	},
	purchase_type(frm) {
		if (frm.doc.purchase_type === "Service" && frm.doc.incoterm) frm.set_value("incoterm", null);
	},
});

frappe.ui.form.on("Purchase Order Item", {
	custom_vendor_contract(frm) {
		load_po_contract_terms(frm);
	},
});
