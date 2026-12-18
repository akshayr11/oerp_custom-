// // Copyright (c) 2026, akshay and contributors
// // For license information, please see license.txt
//
// const CERT_METHOD = "oerp_custom.overrides.equipment_certificate.get_certificates";
//
// frappe.ui.form.on("Equipment Certificate Renewal", {
// 	setup(frm) {
// 		frm.set_query("certificate_type", "renewals", () => ({
// 			filters: { name: ["in", (frm._certificate_rows || []).map((r) => r.certificate_type)] },
// 		}));
// 	},
//
// 	onload(frm) {
// 		load_certificates(frm);
// 	},
//
// 	equipment(frm) {
// 		// another equipment: the rows picked for the old one no longer apply
// 		frm.clear_table("renewals");
// 		frm.refresh_field("renewals");
// 		if (!frm.doc.equipment) {
// 			frm.set_value("vehicle_number", "");
// 		} else {
// 			frappe.call({
// 				method: "oerp_custom.overrides.equipment_certificate.get_vehicle_numbers",
// 				args: { equipment: frm.doc.equipment },
// 				callback(r) {
// 					const regs = r.message || [];
// 					frm.set_df_property("vehicle_number", "options", regs);
// 					frm.set_value("vehicle_number", regs.length === 1 ? regs[0] : "");
// 				},
// 			});
// 		}
// 		load_certificates(frm);
// 	},
//
// 	vehicle_number(frm) {
// 		frm.clear_table("renewals");
// 		frm.refresh_field("renewals");
// 		load_certificates(frm);
// 	},
// });
//
// frappe.ui.form.on("Equipment Certificate Renewal Detail", {
// 	certificate_type(frm, cdt, cdn) {
// 		const row = locals[cdt][cdn];
// 		const current = (frm._certificate_rows || []).find((r) => r.certificate_type === row.certificate_type);
// 		frappe.model.set_value(cdt, cdn, {
// 			equipment_certificate: frm._certificate || null,
// 			previous_issue_date: current ? current.issue_date : null,
// 			previous_expiry_date: current ? current.expiry_date : null,
// 		});
// 		suggest_new_expiry_date(frm, cdt, cdn);
// 	},
//
// 	new_issue_date(frm, cdt, cdn) {
// 		suggest_new_expiry_date(frm, cdt, cdn);
// 	},
// });
//
// function load_certificates(frm) {
// 	frm._certificate = null;
// 	frm._certificate_rows = [];
// 	if (!frm.doc.equipment) return;
// 	frappe.xcall(CERT_METHOD, { equipment: frm.doc.equipment, vehicle_number: frm.doc.vehicle_number }).then((r) => {
// 		frm._certificate = r.certificate;
// 		frm._certificate_rows = r.rows || [];
// 		if (!r.certificate) {
// 			frm.set_intro(__("This equipment has no Equipment Certificate yet."), "orange");
// 		} else {
// 			frm.set_intro("");
// 		}
// 	});
// }
//
// function suggest_new_expiry_date(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	if (!(row.certificate_type && row.new_issue_date)) {
// 		return;
// 	}
// 	frappe.call({
// 		method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
// 		args: { certificate_type: row.certificate_type, issue_date: row.new_issue_date },
// 		callback(r) {
// 			if (r.message) {
// 				frappe.model.set_value(cdt, cdn, "new_expiry_date", r.message);
// 			}
// 		},
// 	});
// }


// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

const CERT_METHOD =
    "oerp_custom.overrides.equipment_certificate.get_certificate_for_renewal";

frappe.ui.form.on("Equipment Certificate Renewal", {
    setup(frm) {
        frm.set_query("certificate_type", "renewals", () => ({
            filters: {
                name: [
                    "in",
                    (frm._certificate_rows || []).map(
                        r => r.certificate_type
                    )
                ]
            }
        }));
    },

    onload(frm) {
        if (frm.doc.docstatus === 0) {
            return load_certificates(frm);
        }
    },

    async equipment_certificate(frm) {
        const selected = frm.doc.equipment_certificate;

        const rows = frm.doc.renewals || [];

        if (rows.some(r => r.equipment_certificate !== selected)) {
            frm.clear_table("renewals");
            frm.refresh_field("renewals");
        }

        return load_certificates(frm);
    }
});


frappe.ui.form.on("Equipment Certificate Renewal Detail", {
    async certificate_type(frm, cdt, cdn) {
        const row = locals[cdt][cdn];

        const current = (frm._certificate_rows || []).find(
            r => r.certificate_type === row.certificate_type
        );

        await frappe.model.set_value(cdt, cdn, {
            equipment_certificate: frm.doc.equipment_certificate || null,
            previous_issue_date: current ? current.issue_date : null,
            previous_expiry_date: current ? current.expiry_date : null,
            new_expiry_date: null
        });

        return suggest_new_expiry_date(frm, cdt, cdn);
    },

    new_issue_date(frm, cdt, cdn) {
        return suggest_new_expiry_date(frm, cdt, cdn);
    }
});


async function load_certificates(frm) {
    frm._certificate_rows = [];

    let certificate = frm.doc.equipment_certificate;

    if (!certificate && frm.doc.equipment) {
        // Support existing renewal drafts.
        const r = await frappe.call({
            method: "oerp_custom.overrides.equipment_certificate.get_certificates",
            args: {
                equipment: frm.doc.equipment,
                vehicle_number: frm.doc.vehicle_number
            }
        });

        if (r.message && r.message.certificate) {
            await frm.set_value(
                "equipment_certificate",
                r.message.certificate
            );
            return;
        }
    }

    if (!certificate) {
        return;
    }

    const r = await frappe.call({
        method: CERT_METHOD,
        args: {
            equipment_certificate: certificate
        }
    });

    if (!r.message) return;

    if (frm.doc.equipment_certificate !== certificate) {
        return;
    }

    const data = r.message;

    frm._certificate_rows = data.rows || [];

    await frm.set_value({
        equipment: data.equipment,
        equipment_name: data.equipment_name,
        vehicle_number: data.vehicle_number
    });

    if (!frm._certificate_rows.length) {
        frm.set_intro(
            __("This equipment has no certificates to renew."),
            "orange"
        );
    } else {
        frm.set_intro("");
    }
}


async function suggest_new_expiry_date(frm, cdt, cdn) {
    const row = locals[cdt][cdn];

    if (!(row.certificate_type && row.new_issue_date)) {
        return;
    }

    const certificate_type = row.certificate_type;
    const issue_date = row.new_issue_date;

    const r = await frappe.call({
        method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
        args: {
            certificate_type: certificate_type,
            issue_date: issue_date
        }
    });

    if (
        r.message &&
        row.certificate_type === certificate_type &&
        row.new_issue_date === issue_date
    ) {
        await frappe.model.set_value(
            cdt,
            cdn,
            "new_expiry_date",
            r.message
        );
    }
}