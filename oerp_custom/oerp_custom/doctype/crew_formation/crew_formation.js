// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

// Crew Formation: the lists offer only what can be added; the server checks the same on save.
// Employees: active Employees / Hired Employees of the company in no other Active crew.
// Fleet: Equipment Type = an Asset Sub Category or Vehicle/Equipment Hiring; Equipment Number =
// an asset of that sub category, or a vehicle on an active hiring contract, in no other Active crew.
const CREW_METHOD = "oerp_custom.oerp_custom.doctype.crew_formation.crew_formation";

frappe.ui.form.on("Crew Formation", {
	setup(frm) {
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("supervisor", () => ({ filters: { company: frm.doc.company, status: "Active" } }));
		frm.set_query("employee", "employees", () => ({
			query: `${CREW_METHOD}.crew_employee_query`,
			filters: { company: frm.doc.company, crew: frm.doc.name },
		}));
		frm.set_query("operator", "fleet", () => ({ filters: { company: frm.doc.company, status: "Active" } }));
		frm.set_query("equipment_type", "fleet", () => ({ query: `${CREW_METHOD}.get_equipment_types` }));
		frm.set_query("equipment_number", "fleet", (doc, cdt, cdn) => ({
			query: `${CREW_METHOD}.get_equipment_numbers`,
			params: {
				equipment_type: locals[cdt][cdn].equipment_type,
				company: frm.doc.company,
				crew: frm.doc.name,
			},
		}));
	},

	company(frm) {
		if (frm.doc.cost_center) frm.set_value("cost_center", null);
	},
});

frappe.ui.form.on("Crew Formation Employee", {
	employee_type(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "employee", null);
	},

	employee(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.employee) {
			frappe.model.set_value(cdt, cdn, { employee_name: null, designation: null, department: null });
			return;
		}
		frappe.call({
			method: `${CREW_METHOD}.get_member_details`,
			args: { employee_type: row.employee_type, employee: row.employee },
			callback: (r) => r.message && frappe.model.set_value(cdt, cdn, r.message),
		});
	},
});

frappe.ui.form.on("Crew Formation Fleet", {
	equipment_type(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, { equipment_number: null, equipment_name: null, contract_type: null, contract: null });
	},

	equipment_number(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.equipment_number) {
			frappe.model.set_value(cdt, cdn, { equipment_name: null, contract_type: null, contract: null });
			return;
		}
		frappe.call({
			method: `${CREW_METHOD}.get_equipment_details`,
			args: {
				equipment_type: row.equipment_type,
				equipment_number: row.equipment_number,
				company: frm.doc.company,
			},
			callback: (r) => r.message && frappe.model.set_value(cdt, cdn, r.message),
		});
	},
});
