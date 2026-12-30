// // Blanket Order form.
// //
// // - Vendor Contract: picking a submitted contract fills supplier, dates,
// //   company, service type, total operational hours, terms and the item rows
// //   incl. Item Tax Template and Reg No (server:
// //   oerp_custom.overrides.vendor_contract.get_vendor_contract_details).
// // - Naming series follows Service Type (BLR-MAT / BLR-SER / BLR-HIR / BLR-OTH).
// // - Items are not filtered here: they come from the Vendor Contract, whose
// //   item table is filtered by Service Type (see vendor_contract.js).
//
// // Keep in sync with BLANKET_ORDER_SERIES in overrides/blanket_order.py
// const BO_SERIES = {
// 	Material: "BLR-MAT-.YYYY.-.#####",
// 	Service: "BLR-SER-.YYYY.-.#####",
// 	Hiring: "BLR-HIR-.YYYY.-.#####",
// 	Assets: "BLR-AST-.YYYY.-.#####",
// };
// const BO_DEFAULT_SERIES = "BLR-OTH-.YYYY.-.#####";
//
// // Custom Fields on Blanket Order (Customize Form).
// // Keep in sync with BO_VENDOR_CONTRACT_FIELD / BO_SERVICE_TYPE_FIELD in overrides/vendor_contract.py
//
// function set_bo_queries(frm) {
// 	frm.set_query("custom_vendor_contract", () => ({
// 		filters: {
// 			docstatus: 1,
// 			...(frm.doc.supplier ? { vendor: frm.doc.supplier } : {}),
// 		},
// 	}));
// }
//
// frappe.ui.form.on("Blanket Order", {
// 	setup(frm) {
// 		set_bo_queries(frm);
// 	},
//
// 	refresh(frm) {
// 		if (frm.is_new() && frm.doc.docstatus === 0) {
// 			// Series follows Service Type; users don't pick it by hand
// 			frm.set_df_property("naming_series", "read_only", 1);
// 			frm.trigger("custom_contract_service_type");
//
// 			if (frm.doc.custom_vendor_contract && !frm.doc.supplier) {
// 				frm.trigger("custom_vendor_contract");
// 			}
// 		}
// 	},
//
// 	custom_contract_service_type(frm) {
// 		if (frm.is_new()) {
// 		    frm.set_value("naming_series", BO_SERIES[frm.doc.custom_contract_service_type] || BO_DEFAULT_SERIES);
//         }
// 	},
//
// 	async custom_vendor_contract(frm) {
//         if (frm.doc.custom_vendor_contract && frm.doc.docstatus == 0) {
//
//
//         const {message: d} = await frappe.call({
//             method: "oerp_custom.overrides.vendor_contract.get_vendor_contract_details",
//             args: {vendor_contract: frm.doc.custom_vendor_contract},
//             freeze: true,
//         });
//         // if (!d) return;
//         if (!d || frm.doc.docstatus !== 0) return;
//
//         await frm.set_value({
//             blanket_order_type: "Purchasing",
//             supplier: d.supplier,
//             from_date: d.from_date,
//             to_date: d.to_date,
//             custom_contract_service_type: d.service_type, // fires custom_contract_service_type -> sets series
//             custom_total_operational_hours: d.total_operational_hours || 0,
//             ...(d.company ? {company: d.company} : {}),
//         });
//
//         // Terms: template first (ERPNext fills the text from it), then the
//         // contract's own text wins once that fetch has finished.
//         if (d.tc_name) {
//             await frm.set_value("tc_name", d.tc_name);
//         }
//         if (d.terms) {
//             frappe.after_ajax(() => frm.set_value("terms", d.terms));
//         }
//
//         frm.clear_table("items");
//         for (const r of d.items) {
//             if (!r.item_code) continue;
//             const row = frm.add_child("items");
//             await frappe.model.set_value(row.doctype, row.name, "item_code", r.item_code);
//             await frappe.model.set_value(row.doctype, row.name, {
//                 qty: r.qty,
//                 rate: r.rate,
//                 custom_item_tax_template: r.item_tax_template || null,
//                 custom_reg_no: r.reg_no || null,
//             });
//         }
//         frm.refresh_field("items");
//
//         if (d.skipped && d.skipped.length) {
//             frappe.msgprint({
//                 title: __("Items Not Added"),
//                 indicator: "orange",
//                 message:
//                     __("These contract items do not fit Service Type {0} and were left out:", [
//                         `<b>${frappe.utils.escape_html(d.service_type || "")}</b>`,
//                     ]) +
//                     "<ul>" +
//                     d.skipped.map((s) => `<li>${frappe.utils.escape_html(s)}</li>`).join("") +
//                     "</ul>",
//             });
//         }
//     }
// 	},
// });
//
// frappe.ui.form.off("Blanket Order", "set_tc_name_filter");
//
// frappe.ui.form.on("Blanket Order", {
//
//     set_tc_name_filter(frm) {
//
//         const is_draft = frm.doc.docstatus === 0;
//
//         if (frm.doc.blanket_order_type === "Selling") {
//
//             frm.set_df_property("customer", "reqd", 1);
//             frm.set_df_property("supplier", "reqd", 0);
//
//             frm.set_query("tc_name", () => ({
//                 filters: {
//                     selling: 1
//                 }
//             }));
//
//             if (is_draft && frm.doc.supplier) {
//                 return frm.set_value("supplier", "");
//             }
//         }
//
//         if (frm.doc.blanket_order_type === "Purchasing") {
//
//             frm.set_df_property("supplier", "reqd", 1);
//             frm.set_df_property("customer", "reqd", 0);
//
//             frm.set_query("tc_name", () => ({
//                 filters: {
//                     buying: 1
//                 }
//             }));
//
//             if (is_draft && frm.doc.customer) {
//                 return frm.set_value("customer", "");
//             }
//         }
//     }
//
// });

// Blanket Order form.
//
// - Vendor Contract: picking a submitted contract fills supplier, dates,
//   company, service type, total operational hours, terms and the item rows
//   incl. Item Tax Template and Reg No (server:
//   oerp_custom.overrides.vendor_contract.get_vendor_contract_details).
// - Naming series follows Service Type (BLR-MAT / BLR-SER / BLR-HIR / BLR-OTH).
// - Items are not filtered here: they come from the Vendor Contract, whose
//   item table is filtered by Service Type (see vendor_contract.js).

// Keep in sync with BLANKET_ORDER_SERIES in overrides/blanket_order.py
const BO_SERIES = {
	Material: "BLR-MAT-.YYYY.-.#####",
	Service: "BLR-SER-.YYYY.-.#####",
	Hiring: "BLR-HIR-.YYYY.-.#####",
	Assets: "BLR-AST-.YYYY.-.#####",
};
const BO_DEFAULT_SERIES = "BLR-OTH-.YYYY.-.#####";

// Custom Fields on Blanket Order (Customize Form).
// Keep in sync with BO_VENDOR_CONTRACT_FIELD / BO_SERVICE_TYPE_FIELD in overrides/vendor_contract.py

function set_bo_queries(frm) {
	frm.set_query("custom_vendor_contract", () => ({
		filters: {
			docstatus: 1,
			...(frm.doc.supplier ? { vendor: frm.doc.supplier } : {}),
		},
	}));
}

frappe.ui.form.on("Blanket Order", {
	setup(frm) {
		set_bo_queries(frm);
	},

	refresh(frm) {
		if (frm.is_new() && frm.doc.docstatus === 0) {
			// Series follows Service Type; users don't pick it by hand
			frm.set_df_property("naming_series", "read_only", 1);
			frm.trigger("custom_contract_service_type");

			if (frm.doc.custom_vendor_contract && !frm.doc.supplier) {
				frm.trigger("custom_vendor_contract");
			}
		}
	},

	custom_contract_service_type(frm) {
		if (frm.is_new()) {
		    frm.set_value("naming_series", BO_SERIES[frm.doc.custom_contract_service_type] || BO_DEFAULT_SERIES);
        }
	},

	async custom_vendor_contract(frm) {
        if (frm.doc.custom_vendor_contract && frm.doc.docstatus == 0) {


        const {message: d} = await frappe.call({
            method: "oerp_custom.overrides.vendor_contract.get_vendor_contract_details",
            args: {vendor_contract: frm.doc.custom_vendor_contract},
            freeze: true,
        });
        // if (!d) return;
        if (!d || frm.doc.docstatus !== 0) return;

        await frm.set_value({
            blanket_order_type: "Purchasing",
            supplier: d.supplier,
            from_date: d.from_date,
            to_date: d.to_date,
            custom_contract_service_type: d.service_type, // fires custom_contract_service_type -> sets series
            custom_total_operational_hours: d.total_operational_hours || 0,
            ...(d.company ? {company: d.company} : {}),
        });

        for (const field of ["custom_supplier_quotation", "custom_material_request", "custom_contract_currency"]) {
            if (frm.fields_dict[field]) await frm.set_value(field, d[field] || null);
        }

        // Terms: template first (ERPNext fills the text from it), then the
        // contract's own text wins once that fetch has finished.
        if (d.tc_name) {
            await frm.set_value("tc_name", d.tc_name);
        }
        if (d.terms) {
            frappe.after_ajax(() => frm.set_value("terms", d.terms));
        }

        frm.clear_table("items");
        for (const r of d.items) {
            if (!r.item_code) continue;
            const row = frm.add_child("items");
            await frappe.model.set_value(row.doctype, row.name, "item_code", r.item_code);
            await frappe.model.set_value(row.doctype, row.name, {
                qty: r.qty,
                rate: r.rate,
                custom_item_tax_template: r.item_tax_template || null,
                custom_reg_no: r.reg_no || null,
            });
            for (const field of ["custom_vendor_contract_item", "custom_supplier_quotation_item", "custom_material_request_item", "custom_cost_center"]) {
                if (frappe.meta.get_docfield(row.doctype, field, frm.doc.name)) {
                    await frappe.model.set_value(row.doctype, row.name, field, r[field] || null);
                }
            }
        }
        frm.refresh_field("items");

        if (d.skipped && d.skipped.length) {
            frappe.msgprint({
                title: __("Items Not Added"),
                indicator: "orange",
                message:
                    __("These contract items do not fit Service Type {0} and were left out:", [
                        `<b>${frappe.utils.escape_html(d.service_type || "")}</b>`,
                    ]) +
                    "<ul>" +
                    d.skipped.map((s) => `<li>${frappe.utils.escape_html(s)}</li>`).join("") +
                    "</ul>",
            });
        }
    }
	},
});

frappe.ui.form.off("Blanket Order", "set_tc_name_filter");

frappe.ui.form.on("Blanket Order", {

    set_tc_name_filter(frm) {

        const is_draft = frm.doc.docstatus === 0;

        if (frm.doc.blanket_order_type === "Selling") {

            frm.set_df_property("customer", "reqd", 1);
            frm.set_df_property("supplier", "reqd", 0);

            frm.set_query("tc_name", () => ({
                filters: {
                    selling: 1
                }
            }));

            if (is_draft && frm.doc.supplier) {
                return frm.set_value("supplier", "");
            }
        }

        if (frm.doc.blanket_order_type === "Purchasing") {

            frm.set_df_property("supplier", "reqd", 1);
            frm.set_df_property("customer", "reqd", 0);

            frm.set_query("tc_name", () => ({
                filters: {
                    buying: 1
                }
            }));

            if (is_draft && frm.doc.customer) {
                return frm.set_value("customer", "");
            }
        }
    }

});
// How much of each item is used (submitted Purchase Orders), from the warning % on: orange,
// fully used: red. Ordering above the balance is blocked on the Purchase Order
// (overrides/blanket_order_limit.py).
frappe.ui.form.on("Blanket Order", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1 || frm.doc.blanket_order_type !== "Purchasing") return;
		frappe.db.get_single_value("Buying Settings", "custom_blanket_order_warning_percent").then((pct) => {
			const warn = flt(pct) > 0 ? flt(pct) : 80;
			const totals = {};
			(frm.doc.items || []).forEach((d) => {
				const t = (totals[d.item_code] = totals[d.item_code] || { qty: 0, amount: 0, ordered_qty: 0, ordered_amount: 0 });
				t.qty += flt(d.qty);
				t.amount += flt(d.qty) * flt(d.rate);
				t.ordered_qty += flt(d.ordered_qty);
				t.ordered_amount += flt(d.custom_ordered_value);
			});
			const lines = [];
			let worst = 0;
			Object.entries(totals).forEach(([item, t]) => {
				const used = Math.max(t.qty ? (t.ordered_qty / t.qty) * 100 : 0, t.amount ? (t.ordered_amount / t.amount) * 100 : 0);
				worst = Math.max(worst, used);
				if (used >= warn) {
					lines.push(
						__("{0}: {1}% used, balance {2}", [
							item,
							flt(used, 1),
							format_currency(Math.max(t.amount - t.ordered_amount, 0), frm.doc.currency),
						])
					);
				}
			});
			if (lines.length) {
				frm.dashboard.set_headline_alert(lines.join("<br>"), worst >= 100 ? "red" : "orange");
			}
		});
	},
});
