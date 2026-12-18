// Fleet MS Job Card (fleet_ms): Vehicle or Other Equipment, fetched from the
// Inspection. Direct work orders pick it themselves (equipment without a fleet).
// The hidden vehicle fields are cleared on save, not here: fleet_ms' vehicle
// handler errors when the vehicle is set to empty.

frappe.ui.form.on("Fleet MS Job Card", {
	setup(frm) {
		frm.set_query("custom_equipment", () => ({
			query: "oerp_custom.overrides.complaint_maintenance.equipment_without_fleet_query",
		}));
	},

	custom_equipment(frm) {
		// direct work order: previous meter reading of the equipment, as fleet_ms
		// does for a vehicle (with an inspection it comes from the CMR)
		if (frm.doc.inspection_id || !frm.doc.custom_equipment || frm.doc.docstatus !== 0) return;
		frappe.call({
			method: "oerp_custom.overrides.complaint_maintenance.get_meter_details",
			args: { reading_for: "Other Equipment", equipment: frm.doc.custom_equipment },
			callback: (r) => frm.set_value("previous_reading", (r.message || {}).previous_reading || 0),
		});
	},

	custom_maintenance_for(frm) {
		if (frm.doc.custom_maintenance_for !== "Other Equipment" && frm.doc.custom_equipment) {
			frm.set_value({
				custom_equipment: "",
				custom_equipment_name: "",
				custom_equipment_source: "",
				custom_equipment_reg_no: "",
			});
		}
	},
});
