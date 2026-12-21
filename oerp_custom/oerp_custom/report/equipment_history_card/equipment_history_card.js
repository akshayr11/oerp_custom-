// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.query_reports["Equipment History Card"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.year_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.year_end(),
			reqd: 1,
		},
		{
			// blank = every enabled equipment
			fieldname: "equipment",
			label: __("Equipment"),
			fieldtype: "Link",
			options: "Equipment Register",
			get_query: () => ({ filters: { disabled: 0 } }),
		},
	],
};
