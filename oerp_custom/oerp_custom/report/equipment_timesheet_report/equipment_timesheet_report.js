// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.query_reports["Equipment Timesheet Report"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_end(),
			reqd: 1,
		},
		{
			fieldname: "vendor",
			label: __("Vendor"),
			fieldtype: "Link",
			options: "Supplier",
		},
		{
			fieldname: "hiring_contract",
			label: __("Contract No"),
			fieldtype: "Link",
			options: "Hiring Contract",
		},
		{
			fieldname: "cost_center",
			label: __("Location"),
			fieldtype: "Link",
			options: "Cost Center",
		},
	],
};
