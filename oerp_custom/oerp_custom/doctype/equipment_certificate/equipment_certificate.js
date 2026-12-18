// // Copyright (c) 2026, akshay and contributors
// // For license information, please see license.txt
//
// frappe.ui.form.on("Equipment Certificate", {
// 	// setup(frm) {
// 	// 	frm.set_query("certificate_type", "certificates", () => {
// 	// 		return { filters: { current_status: "Active" } };
// 	// 	});
// 	// 	frm.set_query("equipment", () => ({
// 	// 		query: "oerp_custom.overrides.equipment_certificate.equipment_query",
// 	// 	}));
// 	// },
//     setup(frm) {
//         frm.set_query("certificate_type", "certificates", () => {
//             return {
//                 filters: {
//                     current_status: "Active"
//                 }
//             };
//         });
//
//         frm.set_query("equipment_register", () => {
//             return {
//                 filters: {
//                     disabled: 0
//                 }
//             };
//         });
//     },
//
// 	refresh(frm) {
// 		if (!frm.is_new()) {
// 			frm.add_custom_button(__("Renewal"), () => {
// 				// the certificates that need it: Expiring Soon / Expired, else all
// 				const rows = frm.doc.certificates || [];
// 				const due = rows.filter((r) => r.status !== "Active");
// 				frappe.new_doc(
// 					"Equipment Certificate Renewal",
// 					{ equipment: frm.doc.equipment, vehicle_number: frm.doc.vehicle_number },
// 					(doc) => {
// 						(due.length ? due : rows).forEach((r) => {
// 							const row = frappe.model.add_child(doc, "Equipment Certificate Renewal Detail", "renewals");
// 							row.equipment_certificate = frm.doc.name;
// 							row.certificate_type = r.certificate_type;
// 							row.previous_issue_date = r.issue_date;
// 							row.previous_expiry_date = r.expiry_date;
// 						});
// 					}
// 				);
// 			}, __("Create"));
// 		}
//         frm.set_df_property("vehicle_number", "read_only", !!frm.doc.equipment_register);
//         lock_certificate_dates(frm);
// 	},
//
// 	// equipment(frm) {
// 	// 	if (!frm.doc.equipment) {
// 	// 		frm.set_value("vehicle_number", "");
// 	// 		return;
// 	// 	}
// 	// 	frappe.call({
// 	// 		method: "oerp_custom.overrides.equipment_certificate.get_vehicle_numbers",
// 	// 		args: { equipment: frm.doc.equipment },
// 	// 		callback(r) {
// 	// 			const regs = r.message || [];
// 	// 			frm.set_df_property("vehicle_number", "options", regs);
// 	// 			if (regs.length === 1) {
// 	// 				frm.set_value("vehicle_number", regs[0]);
// 	// 			} else {
// 	// 				frm.set_value("vehicle_number", "");
// 	// 				if (regs.length > 1) {
// 	// 					frappe.msgprint(
// 	// 						__("This equipment has more than one Registration No. Please pick the right one: {0}", [regs.join(", ")])
// 	// 					);
// 	// 				}
// 	// 			}
// 	// 		},
// 	// 	});
// 	// },
//     async equipment_register(frm) {
//         const equipment_register = frm.doc.equipment_register;
//
//         if (!equipment_register) {
//             await frm.set_value({
//                 equipment: "",
//                 equipment_name: "",
//                 vehicle_number: ""
//             });
//             return;
//         }
//
//         const r = await frappe.call({
//             method: "oerp_custom.overrides.equipment_certificate.get_equipment_register_details",
//             args: {
//                 equipment_register: equipment_register
//             }
//         });
//
//         if (!r.message) return;
//
//         if (frm.doc.equipment_register !== equipment_register) {
//             return;
//         }
//
//         await frm.set_value({
//             equipment: r.message.equipment,
//             equipment_name: r.message.equipment_name,
//             vehicle_number: r.message.vehicle_number
//         });
//     },
//     onload(frm) {
//         set_saved_certificate_dates(frm);
//     },
//
//     after_save(frm) {
//         set_saved_certificate_dates(frm);
//         lock_certificate_dates(frm);
//     },
// });
// //
// // frappe.ui.form.on("Equipment Certificate Detail", {
// // 	certificate_type(frm, cdt, cdn) {
// // 		suggest_expiry_date(cdt, cdn);
// // 	},
// //
// // 	issue_date(frm, cdt, cdn) {
// // 		suggest_expiry_date(cdt, cdn);
// // 	},
// // });
//
// frappe.ui.form.on("Equipment Certificate Detail", {
//     certificate_type(frm, cdt, cdn) {
//         suggest_expiry_date(frm, cdt, cdn);
//     },
//
//     issue_date(frm, cdt, cdn) {
//         suggest_expiry_date(frm, cdt, cdn);
//     },
//
//     form_render(frm, cdt, cdn) {
//         lock_certificate_dates(frm);
//     }
// });
//
//
// function suggest_expiry_date_old(cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	if (!(row.certificate_type && row.issue_date)) {
// 		return;
// 	}
// 	frappe.call({
// 		method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
// 		args: { certificate_type: row.certificate_type, issue_date: row.issue_date },
// 		callback(r) {
// 			if (r.message) {
// 				frappe.model.set_value(cdt, cdn, "expiry_date", r.message);
// 			}
// 		},
// 	});
// }
//
//
// function suggest_expiry_date(frm, cdt, cdn) {
//     const row = locals[cdt][cdn];
//
//     if ((frm.saved_certificate_dates || {})[row.name]) {
//         return;
//     }
//
//     if (!(row.certificate_type && row.issue_date)) {
//         return;
//     }
//
//     if (row.expiry_date) {
//         return;
//     }
//
//     const certificate_type = row.certificate_type;
//     const issue_date = row.issue_date;
//
//     frappe.call({
//         method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
//         args: {
//             certificate_type: certificate_type,
//             issue_date: issue_date
//         },
//         callback(r) {
//             if (
//                 r.message &&
//                 !row.expiry_date &&
//                 row.certificate_type === certificate_type &&
//                 row.issue_date === issue_date
//             ) {
//                 frappe.model.set_value(
//                     cdt,
//                     cdn,
//                     "expiry_date",
//                     r.message
//                 );
//             }
//         }
//     });
// }
//
//
// function set_saved_certificate_dates(frm) {
//     frm.saved_certificate_dates = {};
//
//     (frm.doc.certificates || []).forEach(row => {
//         if (!row.__islocal && row.expiry_date) {
//             frm.saved_certificate_dates[row.name] = row.expiry_date;
//         }
//     });
// }
//
//
// function lock_certificate_dates(frm) {
//     const grid = frm.fields_dict.certificates.grid;
//
//     (grid.grid_rows || []).forEach(grid_row => {
//         const row = grid_row.doc;
//
//         if (!row) return;
//
//         const locked = !!(
//             frm.saved_certificate_dates || {}
//         )[row.name];
//
//         grid_row.toggle_editable("expiry_date", !locked);
//         grid_row.toggle_editable("certificate_type", !locked);
//     });
// }


// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.ui.form.on("Equipment Certificate", {
    setup(frm) {
        frm.set_query("certificate_type", "certificates", () => {
            return {
                filters: {
                    current_status: "Active"
                }
            };
        });

        frm.set_query("equipment_register", () => {
            return {
                filters: {
                    disabled: 0
                }
            };
        });

        $(frm.wrapper).on("grid-row-render.equipment_certificate",
            function(event, grid_row) {
                if (grid_row.grid.df.fieldname === "certificates") {
                    lock_certificate_row(frm, grid_row);
                }
            }
        );
    },

    onload(frm) {
        set_saved_certificate_dates(frm);
    },

    refresh(frm) {
        if (!frm.is_dirty()) {
            set_saved_certificate_dates(frm);
        }

        frm.set_df_property(
            "vehicle_number",
            "read_only",
            !!frm.doc.equipment_register || !frm.is_new()
        );

        frm.set_df_property(
            "equipment_register",
            "read_only",
            !!frm.saved_equipment_register
        );

        lock_certificate_dates(frm);

        if (!frm.is_new()) {
            frm.add_custom_button(__("Renewal"), () => {

                if (frm.is_dirty()) {
                    frappe.msgprint(
                        __("Please save the Equipment Certificate before creating a Renewal.")
                    );
                    return;
                }

                const rows = frm.doc.certificates || [];

                if (!rows.length) {
                    frappe.msgprint(__("There are no certificates to renew."));
                    return;
                }

                const due = rows.filter(
                    r => r.status !== "Active"
                );

                frappe.new_doc(
                    "Equipment Certificate Renewal",
                    {
                        equipment_certificate: frm.doc.name,
                        equipment: frm.doc.equipment,
                        equipment_name: frm.doc.equipment_name,
                        vehicle_number: frm.doc.vehicle_number
                    },
                    doc => {
                        (due.length ? due : rows).forEach(r => {

                            const row = frappe.model.add_child(
                                doc,
                                "Equipment Certificate Renewal Detail",
                                "renewals"
                            );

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

    async equipment_register(frm) {
        const equipment_register = frm.doc.equipment_register;

        if (!equipment_register) {

            if (frm.is_new()) {
                await frm.set_value({
                    equipment: "",
                    equipment_name: "",
                    vehicle_number: ""
                });
            } else {
                await frm.set_value({
                    equipment: frm.saved_equipment_details?.equipment || "",
                    equipment_name: frm.saved_equipment_details?.equipment_name || "",
                    vehicle_number: frm.saved_equipment_details?.vehicle_number || ""
                });
            }

            frm.set_df_property(
                "vehicle_number",
                "read_only",
                !frm.is_new()
            );

            return;
        }

        const r = await frappe.call({
            method: "oerp_custom.overrides.equipment_certificate.get_equipment_register_details",
            args: {
                equipment_register: equipment_register
            }
        });

        if (!r.message) return;

        if (frm.doc.equipment_register !== equipment_register) {
            return;
        }

        await frm.set_value({
            equipment: r.message.equipment,
            equipment_name: r.message.equipment_name,
            vehicle_number: r.message.vehicle_number
        });

        frm.set_df_property(
            "vehicle_number",
            "read_only",
            1
        );
    },

    after_save(frm) {
        set_saved_certificate_dates(frm);
        lock_certificate_dates(frm);

        frm.set_df_property(
            "equipment_register",
            "read_only",
            !!frm.saved_equipment_register
        );
    }
});


frappe.ui.form.on("Equipment Certificate Detail", {
    certificate_type(frm, cdt, cdn) {
        return suggest_expiry_date(frm, cdt, cdn);
    },

    issue_date(frm, cdt, cdn) {
        return suggest_expiry_date(frm, cdt, cdn);
    },

    form_render(frm, cdt, cdn) {
        lock_certificate_dates(frm);
    },

    certificates_add(frm, cdt, cdn) {
        lock_certificate_dates(frm);
    }
});


async function suggest_expiry_date(frm, cdt, cdn) {
    const row = locals[cdt][cdn];

    if ((frm.saved_certificate_dates || {})[row.name]) {
        return;
    }

    if (!(row.certificate_type && row.issue_date)) {
        return;
    }

    if (row.expiry_date) {
        return;
    }

    const certificate_type = row.certificate_type;
    const issue_date = row.issue_date;

    const r = await frappe.call({
        method: "oerp_custom.overrides.equipment_certificate.get_expiry_date",
        args: {
            certificate_type: certificate_type,
            issue_date: issue_date
        }
    });

    if (!(frm.doc.certificates || []).some(d => d.name === cdn)) {
        return;
    }

    if (
        r.message &&
        !row.expiry_date &&
        !(frm.saved_certificate_dates || {})[row.name] &&
        row.certificate_type === certificate_type &&
        row.issue_date === issue_date
    ) {
        await frappe.model.set_value(
            cdt,
            cdn,
            "expiry_date",
            r.message
        );
    }
}


function set_saved_certificate_dates(frm) {
    frm.saved_certificate_dates = {};

    if (!frm.is_new()) {
        (frm.doc.certificates || []).forEach(row => {
            if (!row.__islocal && row.expiry_date) {
                frm.saved_certificate_dates[row.name] = row.expiry_date;
            }
        });
    }

    frm.saved_equipment_register = frm.is_new()
        ? null
        : frm.doc.equipment_register;

    frm.saved_equipment_details = {
        equipment: frm.doc.equipment,
        equipment_name: frm.doc.equipment_name,
        vehicle_number: frm.doc.vehicle_number
    };
}


function lock_certificate_dates(frm) {
    const grid = frm.fields_dict.certificates.grid;

    (grid.grid_rows || []).forEach(grid_row => {
        lock_certificate_row(frm, grid_row);
    });
}


function lock_certificate_row(frm, grid_row) {
    const row = grid_row.doc;

    if (!row) return;

    const locked = !!(
        frm.saved_certificate_dates || {}
    )[row.name];

    grid_row.toggle_editable(
        "expiry_date",
        !locked
    );

    grid_row.toggle_editable(
        "certificate_type",
        !locked
    );
}