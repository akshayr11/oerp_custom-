frappe.ui.form.on("Asset Movement", {
	refresh(frm) {
		if (frm.doc.custom_is_hired_asset && frm.doc.custom_hiring_contract && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Fetch Hired Items"), () => fetch_hired_items(frm));
		}
	},
	custom_is_hired_asset(frm) {
		if (!frm.doc.custom_is_hired_asset) {
			frm.set_value("custom_hiring_contract", "");
			frm.clear_table("custom_hired_items");
			frm.refresh_field("custom_hired_items");
		}
	},
});

function fetch_hired_items(frm) {
	frappe.call({
		method: "frappe.client.get",
		args: {
			doctype: "Hiring Contract",
			name: frm.doc.custom_hiring_contract,
		},
		callback: (r) => {
			const items = (r.message && r.message.items) || [];
			if (!items.length) {
				frappe.msgprint(__("No items found on this Hiring Contract."));
				return;
			}
			frm.clear_table("custom_hired_items");
			items.forEach((item) => {
				frm.add_child("custom_hired_items", {
					equipment: item.equipment,
					equipment_name: item.equipment_name,
					vehicle_number: item.vehicle_number,
				});
			});
			frm.refresh_field("custom_hired_items");
		},
	});
}
