// Asset Movement: hired equipment comes from the Equipment Register (Equipment Source = Hired,
// Vendor Contract valid on the movement date), not from one contract. Both tables have Project.
const AM_METHODS = "oerp_custom.overrides.asset_movement";

frappe.ui.form.on("Asset Movement", {
	setup(frm) {
		frm.set_query("equipment_register", "custom_hired_items", () => ({
			query: `${AM_METHODS}.hired_register_query`,
			filters: { transaction_date: frm.doc.transaction_date || "", company: frm.doc.company || "" },
		}));
	},
	refresh(frm) {
		if (frm.doc.custom_is_hired_asset && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Fetch Hired Assets"), () => fetch_hired_items(frm));
		}
	},
	custom_is_hired_asset(frm) {
		if (!frm.doc.custom_is_hired_asset) {
			frm.clear_table("custom_hired_items");
			frm.refresh_field("custom_hired_items");
		}
		frm.refresh();
	},
});

frappe.ui.form.on("Hired Asset Movement Item", {
	equipment_register(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.equipment_register) return;
		frappe.call({
			method: `${AM_METHODS}.get_hired_register_details`,
			args: {
				equipment_register: row.equipment_register,
				transaction_date: frm.doc.transaction_date,
				company: frm.doc.company,
			},
			callback(r) {
				const d = r.message || {};
				// source location / from employee: where it is now and its custodian (Equipment Register)
				["equipment", "equipment_name", "vehicle_number", "vendor_contract", "company", "source_location", "from_employee"].forEach((f) => {
					frappe.model.set_value(cdt, cdn, f, d[f] || "");
				});
				if (!row.project && d.project) {
					frappe.model.set_value(cdt, cdn, "project", d.project);
				}
			},
		});
	},
});

function fetch_hired_items(frm) {
	frappe.call({
		method: `${AM_METHODS}.get_hired_equipment`,
		args: { transaction_date: frm.doc.transaction_date, company: frm.doc.company },
		freeze: true,
		callback(r) {
			const rows = r.message || [];
			if (!rows.length) {
				frappe.msgprint(__("No mobilized hired equipment on a Vendor Contract valid on this date."));
				return;
			}
			// keep what was already entered (locations, employees, project) for registers still listed
			const existing = {};
			(frm.doc.custom_hired_items || []).forEach((d) => (existing[d.equipment_register] = d));
			frm.clear_table("custom_hired_items");
			rows.forEach((d) => {
				const old = existing[d.equipment_register] || {};
				frm.add_child("custom_hired_items", {
					...d,
					project: old.project || d.project,
					source_location: d.source_location || old.source_location,
					target_location: old.target_location,
					from_employee: d.from_employee || old.from_employee,
					to_employee: old.to_employee,
				});
			});
			frm.refresh_field("custom_hired_items");
			frappe.show_alert({ message: __("{0} hired assets fetched", [rows.length]), indicator: "green" });
		},
	});
}
