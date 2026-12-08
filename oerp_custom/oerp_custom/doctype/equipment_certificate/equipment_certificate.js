// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.ui.form.on("Equipment Certificate", {
	setup(frm) {
		frm.set_query("certificate_type", "certificates", () => {
			return { filters: { current_status: "Active" } };
		});
		frm.set_query("equipment", () => ({
			query: "oerp_custom.overrides.equipment_certificate.equipment_query",
		}));
	},

	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Renewal"), () => {
				// the certificates that need it: Expiring Soon / Expired, else all
				const rows = frm.doc.certificates || [];
				const due = rows.filter((r) => r.status !== "Active");
				frappe.new_doc(
					"Equipment Certificate Renewal",
					{ equipment: frm.doc.equipment, vehicle_number: frm.doc.vehicle_number },
					(doc) => {
						(due.length ? due : rows).forEach((r) => {
							const row = frappe.model.add_child(doc, "Equipment Certificate Renewal Detail", "renewals");
							row.equipment_certificate = frm.doc.name;
							row.certificate_type = r.certificate_type;
							row.previous_issue_date = r.issue_date;
							row.previous_expiry_date = r.expiry_date;
						});
					}
				);
			}, __("Create"));
		}
	},

	equipment(frm) {
		if (!frm.doc.equipment) {
			frm.set_value("vehicle_number", "");
			return;
		}
		frappe.call({
			method: "oerp_custom.overrides.equipment_certificate.get_vehicle_numbers",
			args: { equipment: frm.doc.equipment },
			callback(r) {
				const regs = r.message || [];
				frm.set_df_property("vehicle_number", "options", regs);
				if (regs.length === 1) {
					frm.set_value("vehicle_number", regs[0]);
				} else {
					frm.set_value("vehicle_number", "");
					if (regs.length > 1) {
						frappe.msgprint(
							__("This equipment has more than one Registration No. Please pick the right one: {0}", [regs.join(", ")])
						);
					}
				}
			},
		});
	},
});

frappe.ui.form.on("Equipment Certificate Detail", {
	certificate_type(frm, cdt, cdn) {
		suggest_expiry_date(cdt, cdn);
	},

	issue_date(frm, cdt, cdn) {
		suggest_expiry_date(cdt, cdn);
	},
});

function suggest_expiry_date(cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!(row.certificate_type && row.issue_date)) {
		return;
	}
	frappe.call({
		method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
		args: { certificate_type: row.certificate_type, issue_date: row.issue_date },
		callback(r) {
			if (r.message) {
				frappe.model.set_value(cdt, cdn, "expiry_date", r.message);
			}
		},
	});
}
