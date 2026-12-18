// Complaint Maintenance Registration (fleet_ms): Vehicle or Other Equipment.
// Equipment comes from Equipment Register, only those without a Fleet Vehicle.

frappe.ui.form.on("Complaint Maintenance Registration", {
	setup(frm) {
		frm.set_query("custom_equipment", () => ({
			query: "oerp_custom.overrides.complaint_maintenance.equipment_without_fleet_query",
		}));
	},

	refresh(frm) {
		// fleet_ms' Create > Inspection passes a field Fleet Inspection doesn't
		// have, so the Complaint ID (and everything fetched from it) stayed empty
		if (frm.doc.docstatus !== 1) return;
		frm.remove_custom_button(__("Inspection"), __("Create"));
		frm.add_custom_button(
			__("Inspection"),
			() => frappe.new_doc("Fleet Inspection", { complaint_id: frm.doc.name }),
			__("Create")
		);
	},

	custom_equipment(frm) {
		// fleet_ms fills the previous reading for a vehicle; same for equipment
		if (!frm.doc.custom_equipment || frm.doc.docstatus !== 0) return;
		frappe.call({
			method: "oerp_custom.overrides.complaint_maintenance.get_meter_details",
			args: { reading_for: "Other Equipment", equipment: frm.doc.custom_equipment },
			callback: (r) => frm.set_value("previous_reading", (r.message || {}).previous_reading || 0),
		});
	},

	custom_maintenance_for(frm) {
		const clear =
			frm.doc.custom_maintenance_for === "Other Equipment"
				? ["vehicle", "fleet_id", "location"]
				: ["custom_equipment", "custom_equipment_name", "custom_equipment_source", "custom_equipment_reg_no"];
		const values = {};
		clear.filter((f) => frm.doc[f]).forEach((f) => (values[f] = ""));
		if (Object.keys(values).length) frm.set_value(values);
	},
});
