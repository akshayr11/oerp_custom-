// Fleet Meter Reading (fleet_ms): for a Vehicle or an Equipment (Equipment
// Register without a fleet). Shows the asset's Meter Type (KM / Hours) and
// fills the previous reading from the last submitted one.

const FMR_METHOD = "oerp_custom.overrides.complaint_maintenance.get_meter_details";

frappe.ui.form.on("Fleet Meter Reading", {
	setup(frm) {
		frm.set_query("custom_equipment", () => ({
			query: "oerp_custom.overrides.complaint_maintenance.equipment_without_fleet_query",
		}));
	},

	refresh(frm) {
		fmr_set_labels(frm);
	},

	custom_reading_for(frm) {
		const clear =
			frm.doc.custom_reading_for === "Other Equipment"
				? ["fleet_vehicle"]
				: ["custom_equipment", "custom_equipment_name"];
		const values = {};
		clear.filter((f) => frm.doc[f]).forEach((f) => (values[f] = ""));
		if (Object.keys(values).length) frm.set_value(values);
		fmr_load_details(frm);
	},

	fleet_vehicle(frm) {
		fmr_load_details(frm);
	},

	custom_equipment(frm) {
		fmr_load_details(frm);
	},

	current_reading(frm) {
		if (frm.doc.current_reading && cint(frm.doc.previous_reading) > cint(frm.doc.current_reading)) {
			frm.set_value("current_reading", "");
			frappe.throw(__("Current Reading cannot be less than the Previous Reading"));
		}
	},
});

function fmr_load_details(frm) {
	if (frm.doc.docstatus !== 0) return;
	frappe.call({
		method: FMR_METHOD,
		args: {
			reading_for: frm.doc.custom_reading_for,
			fleet_vehicle: frm.doc.fleet_vehicle,
			equipment: frm.doc.custom_equipment,
			exclude: frm.is_new() ? null : frm.doc.name,
		},
		callback(r) {
			const d = r.message || {};
			frm.set_value({
				custom_asset: d.asset || "",
				custom_meter_type: d.meter_type || "",
				previous_reading: d.previous_reading || 0,
			});
			fmr_set_labels(frm);
		},
	});
}

function fmr_set_labels(frm) {
	const unit = frm.doc.custom_meter_type ? ` (${__(frm.doc.custom_meter_type)})` : "";
	frm.set_df_property("previous_reading", "label", __("Previous Reading") + unit);
	frm.set_df_property("current_reading", "label", __("Current Reading") + unit);
}
