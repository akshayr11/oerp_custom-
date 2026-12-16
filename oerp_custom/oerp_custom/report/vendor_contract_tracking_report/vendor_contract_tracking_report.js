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
            reqd: 1
        },
        {
            fieldname: "supplier",
            label: __("Supplier"),
            fieldtype: "Link",
            options: "Supplier"
        },
        {
            fieldname: "vendor_contract",
            label: __("Vendor Contract"),
            fieldtype: "Link",
            options: "Vendor Contract",
            get_query: function () {
                return {
                    filters: {
                        company: frappe.query_report.get_filter_value("company"),
                        docstatus: 1
                    }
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
    ],
    tree: true,
    name_field: "row_id",
    parent_field: "parent_id",
    initial_depth: 1,

    formatter: function (
        value,
        row,
        column,
        data,
        default_formatter
    ) {
        value = default_formatter(
            value,
            row,
            column,
            data
        );

        if (!data) {
            return value;
        }

        if (
            column.fieldname === "transaction" &&
            data.indent === 0
        ) {
            value = `<b>${value}</b>`;
        }

        if (column.fieldname === "status") {
            const colors = {
                "Active": "green",
                "Applied": "green",
                "Completed": "green",
                "Paid": "green",
                "Superseded": "gray",
                "Expired": "red",
                "Overdue": "red",
                "Draft": "orange",
                "Upcoming": "blue",
                "To Receive and Bill": "orange",
                "To Bill": "orange",
                "To Receive": "orange"
            };

            const color = colors[data.status];

            if (color) {
                value = `
                    <span style="color: ${color}; font-weight: 500;">
                        ${value}
                    </span>
                `;
            }
        }

        if (
            column.fieldname === "amount" &&
            data.amount < 0
        ) {
            value = `<span style="color: red;">${value}</span>`;
        }

        return value;
    }
};