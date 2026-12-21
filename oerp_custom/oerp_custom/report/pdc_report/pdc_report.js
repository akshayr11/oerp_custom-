// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.query_reports["PDC Report"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "cheque_type",
			label: __("Issued / Received"),
			fieldtype: "Select",
			options: ["", "Issued", "Received"],
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["", "Unpaid", "Paid"],
		},
		{
			fieldname: "from_date",
			label: __("Cheque Date From"),
			fieldtype: "Date",
		},
		{
			fieldname: "to_date",
			label: __("Cheque Date To"),
			fieldtype: "Date",
		},
		{
			fieldname: "party_type",
			label: __("Party Type"),
			fieldtype: "Link",
			options: "Party Type",
			on_change: () => frappe.query_report.set_filter_value("party", ""),
		},
		{
			fieldname: "party",
			label: __("Party"),
			fieldtype: "Dynamic Link",
			options: "party_type",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "status" && data) {
			value = `<span class="indicator-pill ${data.status === "Paid" ? "green" : "orange"}">${__(data.status)}</span>`;
		}
		return value;
	},
};
