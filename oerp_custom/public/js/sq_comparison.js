// frappe.ui.form.on("SQ Comparison", {
// 	refresh(frm) {
// 		if (frm.doc.docstatus !== 1) return;
// 		frm.remove_custom_button(__("Purchase Order"), __("Create"));
// 		frappe.after_ajax(() => frm.remove_custom_button(__("Purchase Order"), __("Create")));
//
// 		const source = frm.doc.name;
// 		frm.add_custom_button(__("Vendor Contract"), async () => {
// 			const { message: awards } = await frappe.call({
// 				method: "oerp_custom.doctype_functions.vendor_sq_comparison.get_contract_awards",
// 				args: { source_name: source },
// 				freeze: true
// 			});
// 			if (!awards || !awards.length) {
// 				frappe.msgprint(__("No approved Supplier Quotation items are available."));
// 				return;
// 			}
// 			const choices = awards.map((a, i) => ({
// 				label: [a.supplier, a.material_request, a.supplier_quotation,
// 					a.vendor_contract ? __("Existing: {0}", [a.vendor_contract]) : __("Items: {0}", [a.items])].join(" | "),
// 				value: String(i)
// 			}));
// 			const dialog = new frappe.ui.Dialog({
// 				title: __("Create or View Vendor Contract"),
// 				fields: [{
// 					fieldname: "award",
// 					label: __("Approved Supplier / Material Request / Quotation"),
// 					fieldtype: "Select",
// 					options: choices,
// 					default: "0",
// 					reqd: 1
// 				}],
// 				primary_action_label: __("Open"),
// 				async primary_action(values) {
// 					const award = awards[Number(values.award)];
// 					if (!award) return;
// 					if (award.vendor_contract) {
// 						dialog.hide();
// 						frappe.set_route("Form", "Vendor Contract", award.vendor_contract);
// 						return;
// 					}
// 					const { message: doc } = await frappe.call({
// 						method: "oerp_custom.doctype_functions.vendor_sq_comparison.make_vendor_contract",
// 						args: {
// 							source_name: source,
// 							material_request: award.material_request,
// 							supplier_quotation: award.supplier_quotation
// 						},
// 						freeze: true
// 					});
// 					if (!doc) return;
// 					const [mapped] = frappe.model.sync(doc);
// 					dialog.hide();
// 					frappe.set_route("Form", mapped.doctype, mapped.name);
// 				}
// 			});
// 			dialog.show();
// 		}, __("Create"));
// 	}
// });


//30th Dec
frappe.ui.form.on("SQ Comparison", {
	async refresh(frm) {
		if (frm.doc.docstatus !== 1) return;

		const source = frm.doc.name;
		frm.remove_custom_button(__("Purchase Order"), __("Create"));
		frm.remove_custom_button(__("Vendor Contract"), __("Create"));

		const { message: actions } = await frappe.call({
			method: "oerp_custom.doctype_functions.vendor_sq_comparison_routes.get_comparison_actions",
			args: { source_name: source },
		});

		if (!actions || frm.doc.name !== source || frm.doc.docstatus !== 1) return;

		// The purchase_addons controller also adds its original Create button.
		frm.remove_custom_button(__("Purchase Order"), __("Create"));
		frm.remove_custom_button(__("Vendor Contract"), __("Create"));

		if (actions.can_create_purchase_order && actions.po_options.length) {
			frm.add_custom_button(
				__("Purchase Order"),
				() => create_comparison_purchase_order(frm, actions.po_options),
				__("Create")
			);
		}

		if (actions.can_create_vendor_contract) {
			frm.add_custom_button(
				__("Vendor Contract"),
				() => create_comparison_vendor_contract(frm),
				__("Create")
			);
		}

		for (const [doctype, names] of [
			["Purchase Order", actions.purchase_orders],
			["Vendor Contract", actions.vendor_contracts],
		]) {
			frm.remove_custom_button(__(doctype), __("View"));
			if (!names.length) continue;

			frm.add_custom_button(__(doctype), () => {
				frappe.set_route("List", doctype, { name: ["in", names] });
			}, __("View"));
		}
	},
});

function create_comparison_purchase_order(frm, options) {
	const choices = options.map((row, index) => ({
		label: [row.supplier, row.supplier_quotation].join(" | "),
		value: String(index),
	}));

	const dialog = new frappe.ui.Dialog({
		title: __("Create Purchase Order"),
		fields: [{
			fieldname: "quotation",
			label: __("Approved Supplier / Quotation"),
			fieldtype: "Select",
			options: choices,
			default: "0",
			reqd: 1,
		}],
		primary_action_label: __("Create"),
		async primary_action(values) {
			const selected = options[Number(values.quotation)];
			if (!selected) return;

			const { message: doc } = await frappe.call({
				method: "oerp_custom.doctype_functions.vendor_sq_comparison.make_purchase_order",
				args: {
					source_name: frm.doc.name,
					supplier_quotation: selected.supplier_quotation,
				},
				freeze: true,
			});

			if (!doc) return;
			dialog.hide();
			const [mapped] = frappe.model.sync(doc);
			frappe.set_route("Form", mapped.doctype, mapped.name);
		},
	});
	dialog.show();
}

async function create_comparison_vendor_contract(frm) {
	const { message } = await frappe.call({
		method: "oerp_custom.doctype_functions.vendor_sq_comparison.get_contract_awards",
		args: { source_name: frm.doc.name },
		freeze: true,
	});

	const awards = (message || []).filter((row) => !row.vendor_contract);
	if (!awards.length) {
		frappe.msgprint(__("No remaining approved awards are available for Vendor Contract."));
		return;
	}

	const choices = awards.map((row, index) => ({
		label: [
			row.supplier,
			row.material_request,
			row.supplier_quotation,
			__("Items: {0}", [row.items]),
		].join(" | "),
		value: String(index),
	}));

	const dialog = new frappe.ui.Dialog({
		title: __("Create Vendor Contract"),
		fields: [{
			fieldname: "award",
			label: __("Approved Supplier / Material Request / Quotation"),
			fieldtype: "Select",
			options: choices,
			default: "0",
			reqd: 1,
		}],
		primary_action_label: __("Create"),
		async primary_action(values) {
			const award = awards[Number(values.award)];
			if (!award) return;

			const { message: doc } = await frappe.call({
				method: "oerp_custom.doctype_functions.vendor_sq_comparison.make_vendor_contract",
				args: {
					source_name: frm.doc.name,
					material_request: award.material_request,
					supplier_quotation: award.supplier_quotation,
				},
				freeze: true,
			});

			if (!doc) return;
			dialog.hide();
			const [mapped] = frappe.model.sync(doc);
			frappe.set_route("Form", mapped.doctype, mapped.name);
		},
	});
	dialog.show();
}
