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
				frappe.new_doc("Equipment Certificate Renewal", { equipment: frm.doc.equipment }, (doc) => {
					(due.length ? due : rows).forEach((r) => {
						const row = frappe.model.add_child(doc, "Equipment Certificate Renewal Detail", "renewals");
						row.equipment_certificate = frm.doc.name;
						row.certificate_type = r.certificate_type;
						row.previous_issue_date = r.issue_date;
						row.previous_expiry_date = r.expiry_date;
					});
				});
			}, __("Create"));
		}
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
