// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

const CERT_METHOD = "oerp_custom.overrides.equipment_certificate.get_certificates";

frappe.ui.form.on("Equipment Certificate Renewal", {
	setup(frm) {
		frm.set_query("certificate_type", "renewals", () => ({
			filters: { name: ["in", (frm._certificate_rows || []).map((r) => r.certificate_type)] },
		}));
	},

	onload(frm) {
		load_certificates(frm);
	},

	equipment(frm) {
		// another equipment: the rows picked for the old one no longer apply
		frm.clear_table("renewals");
		frm.refresh_field("renewals");
		if (!frm.doc.equipment) {
			frm.set_value("vehicle_number", "");
		} else {
			frappe.call({
				method: "oerp_custom.overrides.equipment_certificate.get_vehicle_numbers",
				args: { equipment: frm.doc.equipment },
				callback(r) {
					const regs = r.message || [];
					frm.set_df_property("vehicle_number", "options", regs);
					frm.set_value("vehicle_number", regs.length === 1 ? regs[0] : "");
				},
			});
		}
		load_certificates(frm);
	},

	vehicle_number(frm) {
		frm.clear_table("renewals");
		frm.refresh_field("renewals");
		load_certificates(frm);
	},
});

frappe.ui.form.on("Equipment Certificate Renewal Detail", {
	certificate_type(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const current = (frm._certificate_rows || []).find((r) => r.certificate_type === row.certificate_type);
		frappe.model.set_value(cdt, cdn, {
			equipment_certificate: frm._certificate || null,
			previous_issue_date: current ? current.issue_date : null,
			previous_expiry_date: current ? current.expiry_date : null,
		});
		suggest_new_expiry_date(frm, cdt, cdn);
	},

	new_issue_date(frm, cdt, cdn) {
		suggest_new_expiry_date(frm, cdt, cdn);
	},
});

function load_certificates(frm) {
	frm._certificate = null;
	frm._certificate_rows = [];
	if (!frm.doc.equipment) return;
	frappe.xcall(CERT_METHOD, { equipment: frm.doc.equipment, vehicle_number: frm.doc.vehicle_number }).then((r) => {
		frm._certificate = r.certificate;
		frm._certificate_rows = r.rows || [];
		if (!r.certificate) {
			frm.set_intro(__("This equipment has no Equipment Certificate yet."), "orange");
		} else {
			frm.set_intro("");
		}
	});
}

function suggest_new_expiry_date(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!(row.certificate_type && row.new_issue_date)) {
		return;
	}
	frappe.call({
		method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
		args: { certificate_type: row.certificate_type, issue_date: row.new_issue_date },
		callback(r) {
			if (r.message) {
				frappe.model.set_value(cdt, cdn, "new_expiry_date", r.message);
			}
		},
	});
}
