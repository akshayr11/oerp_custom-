// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

// Same "Vehicle/Equipment Hiring" Item Group convention used to filter the
// Equipment/Asset link everywhere else in this app (Fleet Hiring Request).
const EQUIPMENT_ITEM_GROUP = "Vehicle/Equipment Hiring";

frappe.ui.form.on("Employee Fines", {
	setup(frm) {
		frm.set_query("equipment", () => {
			return {
				filters: {
					item_group: ["descendants of (inclusive)", EQUIPMENT_ITEM_GROUP],
					is_stock_item: 0,
					disabled: 0,
				},
			};
		});
		frm.set_query("employee", () => ({
			filters: frm.doc.company ? { company: frm.doc.company } : {},
		}));
	},

	company(frm) {
		// the employee list is the company's own: clear one picked from another company
		if (!frm.doc.employee || !frm.doc.company) return;
		const { company, employee } = frm.doc;
		frappe.db.get_value("Employee", employee, "company").then(({ message }) => {
			if (frm.doc.company !== company || frm.doc.employee !== employee) return;
			if (message && message.company !== company) {
				frm.set_value("employee", null);
				frm.set_value("employee_name", null);
			}
		});
	},
});
