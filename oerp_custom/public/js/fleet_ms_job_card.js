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
