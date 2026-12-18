// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.ui.form.on("Fuel Card Master", {
    setup(frm) {
        frm.set_query("equipment", "equipments", () => {
            return {
                filters: {
                    disabled: 0
                }
            };
        });
    }
});