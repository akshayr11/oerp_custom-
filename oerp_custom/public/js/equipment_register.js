// Equipment Register, hired equipment (oerp_custom.overrides.equipment_register):
// Reg No, Meter Type, Location, Custodian and Mobilization Date are entered here, then Status ->
// Mobilized. Once mobilized, Location and Custodian change only through an Asset Movement.
// Changing a Reg No or Meter Type that was set needs a Justification; every change is in the Log.

frappe.ui.form.on("Equipment Register", {
	refresh(frm) {
		const hired = frm.doc.equipment_source === "Hired";
		if (!hired || !frm.fields_dict.custom_equipment_status) return;

		// refresh runs on the saved document
		const mobilized = !frm.is_new() && frm.doc.custom_equipment_status === "Mobilized";
		["custom_location", "custom_custodian"].forEach((f) => frm.set_df_property(f, "read_only", mobilized ? 1 : 0));
		frm.set_df_property("custom_equipment_log", "cannot_add_rows", 1);
		frm.set_df_property("custom_equipment_log", "cannot_delete_rows", 1);
		frm._saved_values = {
			reg_no: frm.doc.reg_no || "",
			custom_meter_type: frm.doc.custom_meter_type || "",
		};
		toggle_justification(frm);

		if (mobilized) {
			frm.dashboard.set_headline(
				__("Mobilized. Location and Custodian change through an Asset Movement."),
				"green"
			);
			frm.add_custom_button(__("Asset Movement"), () => {
				frappe.new_doc("Asset Movement", { custom_is_hired_asset: 1 });
			}, __("Create"));
		} else if (!frm.is_new()) {
			const missing = [
				["reg_no", __("Reg No")],
				["custom_meter_type", __("Meter Type")],
				["custom_location", __("Location")],
				["custom_custodian", __("Custodian")],
				["custom_mobilization_date", __("Mobilization Date")],
			].filter(([f]) => !frm.doc[f]).map(([, label]) => label);
			frm.dashboard.set_headline(
				missing.length
					? __("Not mobilized yet. To mobilize, enter: {0}", [missing.join(", ")])
					: __("Ready: set the Status to Mobilized and save."),
				"orange"
			);
		}
	},
	reg_no: toggle_justification,
	custom_meter_type: toggle_justification,
});

// the justification is asked for once a Reg No / Meter Type that was already set is changed
function toggle_justification(frm) {
	const saved = frm._saved_values || {};
	const changed = ["reg_no", "custom_meter_type"].some(
		(f) => saved[f] && (frm.doc[f] || "") !== saved[f]
	);
	frm.toggle_reqd("custom_change_justification", changed);
}
