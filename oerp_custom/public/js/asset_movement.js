frappe.ui.form.on("Asset Movement", {
	setup(frm) {
		set_equipment_filter(frm);
	},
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
	custom_hiring_contract(frm) {
		frm.doc._contract_units = null;
		frm.clear_table("custom_hired_items");
		frm.refresh_field("custom_hired_items");
	},
});

function set_equipment_filter(frm) {
	frm.set_query("equipment", "custom_hired_items", () => ({
		query: "oerp_custom.overrides.asset_movement.hired_equipment_query",
		filters: { hiring_contract: frm.doc.custom_hiring_contract || "" },
	}));
}

frappe.ui.form.on("Hired Asset Movement Item", {
	equipment(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.equipment || !frm.doc.custom_hiring_contract) return;

		const apply_units = (units) => {
			const matches = units[row.equipment] || [];
			frappe.model.set_value(cdt, cdn, "equipment_name", matches[0] ? matches[0].equipment_name : row.equipment_name);
			if (matches.length === 1) {
				frappe.model.set_value(cdt, cdn, "vehicle_number", matches[0].vehicle_number);
			}
		};

		if (frm.doc._contract_units) {
			apply_units(frm.doc._contract_units);
			return;
		}

		frappe.call({
			method: "oerp_custom.overrides.asset_movement.get_contract_equipment_units",
			args: { hiring_contract: frm.doc.custom_hiring_contract },
			callback(r) {
				frm.doc._contract_units = r.message || {};
				apply_units(frm.doc._contract_units);
			},
		});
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
