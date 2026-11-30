// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

const MONTHS = [
	"January", "February", "March", "April", "May", "June",
	"July", "August", "September", "October", "November", "December",
];

frappe.ui.form.on("Month Closing", {
	setup(frm) {
		frm.set_query("document_type", "closed_documents", () => ({
			filters: { is_submittable: 1, istable: 0 },
		}));
	},

	onload(frm) {
		if (!frm.is_new()) return;
		if (!frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		if (!frm.doc.month || !frm.doc.year) {
			// default: the previous month
			const d = frappe.datetime.add_months(frappe.datetime.get_today(), -1);
			const date = frappe.datetime.str_to_obj(d);
			frm.set_value("month", MONTHS[date.getMonth()]);
			frm.set_value("year", date.getFullYear());
		}
		if (!(frm.doc.closed_documents || []).length) {
			frm.add_child("closed_documents", { document_type: "Purchase Receipt" });
			frm.refresh_field("closed_documents");
		}
	},

	month: (frm) => set_dates(frm),
	year: (frm) => set_dates(frm),
});

function set_dates(frm) {
	const m = MONTHS.indexOf(frm.doc.month);
	if (m < 0 || !frm.doc.year) return;
	const start = frappe.datetime.obj_to_str(new Date(frm.doc.year, m, 1));
	frm.set_value("from_date", start);
	frm.set_value("to_date", frappe.datetime.add_days(frappe.datetime.add_months(start, 1), -1));
}
