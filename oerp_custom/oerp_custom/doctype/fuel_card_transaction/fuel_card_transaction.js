// // Copyright (c) 2026, akshay and contributors
// // For license information, please see license.txt
//
// frappe.ui.form.on("Fuel Card Transaction", {
// 	setup(frm) {
// 		frm.set_query("fuel_card", () => {
// 			return { filters: { status: "Active" } };
// 		});
//
// 		frm.set_query("equipment", () => {
// 			return {
// 				query: "oerp_custom.overrides.fuel_card_transaction.equipment_query",
// 				filters: { fuel_card: frm.doc.fuel_card },
// 			};
// 		});
// 	},
//
// 	fuel_card(frm) {
// 		frm.set_value("equipment", null);
// 		frm.set_df_property("equipment", "read_only", 0);
//
// 		if (!frm.doc.fuel_card) {
// 			return;
// 		}
// 		frappe.call({
// 			method: "oerp_custom.overrides.fuel_card_transaction.get_card_equipment",
// 			args: { fuel_card: frm.doc.fuel_card },
// 			callback(r) {
// 				const linked = r.message || [];
// 				if (linked.length === 1) {
// 					frm.set_value("equipment", linked[0]);
// 					frm.set_df_property("equipment", "read_only", 1);
// 				}
// 				update_preview(frm);
// 			},
// 		});
// 	},
//
// 	transaction_date(frm) {
// 		update_preview(frm);
// 	},
//
// 	quantity(frm) {
// 		update_preview(frm);
// 	},
//     async equipment(frm) {
//         const equipment = frm.doc.equipment;
//
//         if (!equipment) {
//             await frm.set_value({
//                 equipment_name: "",
//                 vehicle_number: "",
//                 location: ""
//             });
//
//             return;
//         }
//
//         const r = await frappe.call({
//             method: "oerp_custom.overrides.fuel_card_transaction.get_equipment_details",
//             args: {
//                 equipment: equipment
//             }
//         });
//
//         if (
//             !r.message ||
//             frm.doc.equipment !== equipment
//         ) {
//             return;
//         }
//
//         await frm.set_value({
//             equipment_name: r.message.equipment_name,
//             vehicle_number: r.message.vehicle_number,
//             location: r.message.location
//         });
//     },
// });
//
// function update_preview(frm) {
// 	if (!(frm.doc.fuel_card && frm.doc.transaction_date)) {
// 		return;
// 	}
//
// 	frappe.call({
// 		method: "oerp_custom.overrides.fuel_card_transaction.get_fuel_price_for_card",
// 		args: { fuel_card: frm.doc.fuel_card, transaction_date: frm.doc.transaction_date },
// 		callback(r) {
// 			if (r.message !== undefined) {
// 				frm.set_value("fuel_price", r.message);
// 			}
// 		},
// 	});
//
// 	frappe.call({
// 		method: "oerp_custom.overrides.fuel_card_transaction.get_balance_preview",
// 		args: {
// 			fuel_card: frm.doc.fuel_card,
// 			transaction_date: frm.doc.transaction_date,
// 			quantity: frm.doc.quantity || 0,
// 			exclude_name: frm.doc.name,
// 		},
// 		callback(r) {
// 			if (r.message !== undefined) {
// 				frm.set_value("balance_quantity", r.message);
// 			}
// 		},
// 	});
// }

// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.ui.form.on("Fuel Card Transaction", {

    setup(frm) {
        frm.set_query("fuel_card", () => {
            return {
                filters: {
                    status: "Active"
                }
            };
        });

        frm.set_query("equipment", () => {
            return {
                query: "oerp_custom.overrides.fuel_card_transaction.equipment_query",
                filters: {
                    fuel_card: frm.doc.fuel_card
                }
            };
        });
    },

    refresh(frm) {
        if (frm.doc.docstatus === 0) {
            set_equipment_read_only(frm);
        }
    },

    async fuel_card(frm) {
        const fuel_card = frm.doc.fuel_card;

        frm.set_df_property("equipment", "read_only", 0);

        await frm.set_value({
            equipment: "",
            equipment_name: "",
            vehicle_number: "",
            location: "",
            fuel_price: 0,
            balance_quantity: 0
        });

        if (!fuel_card) {
            return;
        }

        if (frm.doc.fuel_card !== fuel_card) {
            return;
        }

        const r = await frappe.call({
            method: "oerp_custom.overrides.fuel_card_transaction.get_card_equipment",
            args: {
                fuel_card: fuel_card
            }
        });

        if (frm.doc.fuel_card !== fuel_card) {
            return;
        }

        const linked = r.message || [];

        if (linked.length === 1) {
            await frm.set_value("equipment", linked[0]);

            if (frm.doc.fuel_card === fuel_card) {
                frm.set_df_property("equipment", "read_only", 1);
            }
        }

        update_preview(frm);
    },

    async equipment(frm) {
        const equipment = frm.doc.equipment;

        await frm.set_value({
            equipment_name: "",
            vehicle_number: "",
            location: ""
        });

        if (!equipment) {
            return;
        }

        if (frm.doc.equipment !== equipment) {
            return;
        }

        const r = await frappe.call({
            method: "oerp_custom.overrides.fuel_card_transaction.get_equipment_details",
            args: {
                equipment: equipment
            }
        });

        if (frm.doc.equipment !== equipment) {
            return;
        }

        if (r.message) {
            await frm.set_value({
                equipment_name: r.message.equipment_name || "",
                vehicle_number: r.message.vehicle_number || "",
                location: r.message.location || ""
            });
        }
    },

    transaction_date(frm) {
        update_preview(frm);
    },

    quantity(frm) {
        update_preview(frm);
    }
});


async function set_equipment_read_only(frm) {
    frm.set_df_property("equipment", "read_only", 0);

    const fuel_card = frm.doc.fuel_card;

    if (!fuel_card) {
        return;
    }

    const r = await frappe.call({
        method: "oerp_custom.overrides.fuel_card_transaction.get_card_equipment",
        args: {
            fuel_card: fuel_card
        }
    });

    if (frm.doc.fuel_card !== fuel_card) {
        return;
    }

    const linked = r.message || [];

    frm.set_df_property(
        "equipment",
        "read_only",
        linked.length === 1 && frm.doc.equipment === linked[0] ? 1 : 0
    );
}


function update_preview(frm) {
    const fuel_card = frm.doc.fuel_card;
    const transaction_date = frm.doc.transaction_date;
    const quantity = frm.doc.quantity || 0;

    if (!(fuel_card && transaction_date)) {
        frm.set_value({
            fuel_price: 0,
            balance_quantity: 0
        });

        return;
    }

    frappe.call({
        method: "oerp_custom.overrides.fuel_card_transaction.get_fuel_price_for_card",
        args: {
            fuel_card: fuel_card,
            transaction_date: transaction_date
        },
        callback(r) {
            if (
                r.message !== undefined &&
                frm.doc.fuel_card === fuel_card &&
                frm.doc.transaction_date === transaction_date
            ) {
                frm.set_value("fuel_price", r.message);
            }
        }
    });

    frappe.call({
        method: "oerp_custom.overrides.fuel_card_transaction.get_balance_preview",
        args: {
            fuel_card: fuel_card,
            transaction_date: transaction_date,
            quantity: quantity,
            exclude_name: frm.doc.name
        },
        callback(r) {
            if (
                r.message !== undefined &&
                frm.doc.fuel_card === fuel_card &&
                frm.doc.transaction_date === transaction_date &&
                (frm.doc.quantity || 0) === quantity
            ) {
                frm.set_value("balance_quantity", r.message);
            }
        }
    });
}