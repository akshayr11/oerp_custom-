// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.query_reports["Vendor Contract Tracking Report"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_user_default("Company"),
            reqd: 1,
            on_change: function () {
                frappe.query_report.set_filter_value(
                    "vendor_contract", ""
                );

                frappe.query_report.refresh();
            }
        },
        {
            fieldname: "supplier",
            label: __("Supplier"),
            fieldtype: "Link",
            options: "Supplier",
            on_change: function () {
                frappe.query_report.set_filter_value(
                    "vendor_contract", ""
                );

                frappe.query_report.refresh();
            }
        },
        {
            fieldname: "vendor_contract",
            label: __("Vendor Contract"),
            fieldtype: "Link",
            options: "Vendor Contract",
            get_query: function () {
                const filters = {
                    docstatus: 1
                };

                const company = frappe.query_report.get_filter_value(
                    "company"
                );

                const supplier = frappe.query_report.get_filter_value(
                    "supplier"
                );

                if (company) {
                    filters.company = company;
                }

                if (supplier) {
                    filters.vendor = supplier;
                }

                return {
                    filters: filters
                };
            }
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date"
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date"
        }
    ]
};