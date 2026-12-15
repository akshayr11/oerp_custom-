// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

// Crew Transfer: Linked Cost Center and the crew's employees / fleet come from the crew (Get Crew
// Details); on submit the crew moves to the Target Cost Center for Transfer From - To.
const CREW_TRANSFER_METHOD = "oerp_custom.oerp_custom.doctype.crew_transfer.crew_transfer";

frappe.ui.form.on("Crew Transfer", {
	setup(frm) {
		frm.set_query("crew", () => ({ filters: { status: "Active" } }));
		frm.set_query("target_cost_center", () => ({
			filters: {
				company: frm.doc.company,
				is_group: 0,
				disabled: 0,
				name: ["!=", frm.doc.current_cost_center || ""],
			},
		}));
	},

	refresh(frm) {
		const colors = { Scheduled: "blue", "In Progress": "orange", Completed: "green", Cancelled: "red" };
		if (frm.doc.docstatus && colors[frm.doc.status]) {
			frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status]);
		}
	},

	crew(frm) {
		frm.clear_table("employees");
		frm.clear_table("fleet");
		frm.refresh_fields(["employees", "fleet"]);
		if (frm.doc.crew) {
			load_crew_details(frm);
		} else {
			frm.set_value("current_cost_center", null);
		}
	},

	get_crew_details(frm) {
		load_crew_details(frm);
	},
});

function load_crew_details(frm) {
	if (!frm.doc.crew) {
		frappe.msgprint(__("Select a Crew first."));
		return;
	}
	frappe.call({
		method: `${CREW_TRANSFER_METHOD}.get_crew_details`,
		args: { crew: frm.doc.crew },
		freeze: true,
		callback: ({ message }) => {
			if (!message) return;
			frm.set_value("current_cost_center", message.current_cost_center);
			frm.clear_table("employees");
			frm.clear_table("fleet");
			(message.employees || []).forEach((row) => frm.add_child("employees", row));
			(message.fleet || []).forEach((row) => frm.add_child("fleet", row));
			frm.refresh_fields(["employees", "fleet"]);
		},
	});
}
