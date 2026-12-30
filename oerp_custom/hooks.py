app_name = "oerp_custom"
app_title = "Oerp Custom"
app_publisher = "akshay"
app_description = "akshay"
app_email = "akshay.r.ravi@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "oerp_custom",
# 		"logo": "/assets/oerp_custom/logo.png",
# 		"title": "Oerp Custom",
# 		"route": "/oerp_custom",
# 		"has_permission": "oerp_custom.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = "/assets/oerp_custom/css/oerp_custom.css"
# app_include_js = "/assets/oerp_custom/js/oerp_custom.js"

# include js, css files in header of web template
# web_include_css = "/assets/oerp_custom/css/oerp_custom.css"
# web_include_js = "/assets/oerp_custom/js/oerp_custom.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "oerp_custom/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
doctype_list_js = {
    "Purchase Order": "public/js/purchase_order_list.js"
}

doctype_js = {
    "Purchase Order": [
        "public/js/purchase_order.js",
        "public/js/contract_variation/purchase_order.js",
    ],
    "Purchase Receipt": "public/js/purchase_receipt.js",
    "Request for Quotation": "public/js/rfq.js",
    "Equipment Register": "public/js/equipment_register.js",
    "Supplier": "public/js/supplier.js",
    "Supplier Quotation": "public/js/supplier_quotation.js",
    "Payment Entry": "public/js/payment_entry.js",
    "Item": "public/js/item.js",
    "Blanket Order": [
        "public/js/blanket_order.js",
        "public/js/contract_variation/blanket_order.js",
    ],
    "Material Request": [
        "public/js/material_request.js",
        "public/js/material_request_contract.js",
        "public/js/contract_variation/material_request.js",
    ],
    "Period Closing Voucher": "public/js/period_closing_voucher.js",
    "Sales Invoice": "public/js/sales_invoice.js",
    "Stock Entry": "public/js/stock_entry.js",
    "Asset Movement": "public/js/asset_movement.js",
    "Complaint Maintenance Registration": "public/js/complaint_maintenance_registration.js",
    "Fleet MS Job Card": "public/js/fleet_ms_job_card.js",
    "Fleet Meter Reading": "public/js/fleet_meter_reading.js",
    "Fleet Maintenance Plan Assignment": "public/js/fleet_maintenance_plan_assignment.js",
	"SQ Comparison": "public/js/sq_comparison.js",
}

# Data records this app depends on but that don't live in any doctype/*.json
# file: the Workflow States (approval-stage names, not roles) and Workflows
# for the Transport module doctypes. Exported so `bench migrate` recreates
# them on any site, instead of relying on the one-off setup_workflow.run
# scripts having been run there by hand.
#
# No Role fixture: every workflow transition and DocPerm here uses System
# Manager only — no roles/permissions spec was given, so nothing is gated by
# an invented role. Wire up real roles once you have them.

doc_events = {
    # Month Closing: no submit / cancel in a closed month (Purchase Receipt by default)
    "*": {
        "before_submit": "oerp_custom.overrides.month_closing.check_month_closing",
        "before_cancel": "oerp_custom.overrides.month_closing.check_month_closing",
    },
    # Yearly closing: the whole Fiscal Year, Closing Account Head = Retained Earnings
    "Period Closing Voucher": {
        "before_validate": "oerp_custom.overrides.month_closing.set_period_closing_defaults",
    },
    "Purchase Order": {
        "before_insert": "oerp_custom.overrides.service_naming.before_insert_purchase_order",
        "validate": [
            "oerp_custom.doctype_functions.contract_variation_integration.validate_contract_scope",
            "oerp_custom.overrides.po_contract_terms.apply_contract_terms",
            "oerp_custom.overrides.purchase_order.validate_blanket_order_rate",
            "oerp_custom.overrides.blanket_order_limit.validate_blanket_order_balance",
            "oerp_custom.overrides.service_naming.apply_po_naming",
            "oerp_custom.overrides.purchase_order.prefix_blanket_order_po_name",
            "oerp_custom.doctype_functions.contract_variation_integration.po_guard",
	        "oerp_custom.doctype_functions.vendor_sq_comparison.validate_purchase_order",
        ],
        "before_submit": [
            "oerp_custom.overrides.purchase_order.validate_po_date_within_blanket_order",
            "oerp_custom.doctype_functions.contract_variation_integration.po_guard",
            "oerp_custom.overrides.purchase_order.enforce_contract_po_details",
			"oerp_custom.overrides.blanket_order_rows.validate_purchase_order_rows",
	        "oerp_custom.doctype_functions.vendor_sq_comparison.validate_purchase_order",
        ],
        "before_cancel": [
            "oerp_custom.doctype_functions.contract_variation_integration.po_guard",
        ],
        "on_submit": [
            "oerp_custom.overrides.purchase_order.update_blanket_order_ordered_value",
            "oerp_custom.overrides.blanket_order_limit.notify_blanket_order_usage",
        ],
        "on_cancel": "oerp_custom.overrides.purchase_order.update_blanket_order_ordered_value",
        "before_update_after_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.po_guard",
			"oerp_custom.overrides.blanket_order_rows.validate_purchase_order_rows",
	        "oerp_custom.doctype_functions.vendor_sq_comparison.validate_purchase_order",
        ],
        "on_update_after_submit": "oerp_custom.overrides.purchase_order.update_blanket_order_ordered_value",
        "before_save": "oerp_custom.overrides.purchase_order.enforce_contract_po_details",
    },

    "Material Request": {
        "before_insert": "oerp_custom.overrides.service_naming.before_insert_material_request",
        "validate": [
            "oerp_custom.overrides.service_naming.validate_material_request",
            "oerp_custom.overrides.material_request_contract.validate_mr_contract_type",
            "oerp_custom.doctype_functions.contract_variation.validate_variation_draft",
            "oerp_custom.doctype_functions.contract_variation.validate_contract_variation_allowed",
            "oerp_custom.doctype_functions.contract_variation.set_variation_mr_type",
        ],
        "before_validate": "oerp_custom.doctype_functions.contract_variation.set_variation_mr_type",
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation.before_submit_variation",
        ],
        "on_submit": [
            "oerp_custom.doctype_functions.contract_variation.apply_contract_variation",
        ],
        "before_cancel": [
            "oerp_custom.doctype_functions.contract_variation.validate_variation_cancellation",
        ],
        "before_update_after_submit": [
            "oerp_custom.doctype_functions.contract_variation.protect_submitted_variation",
        ],
    },

    "Stock Entry": {
        "on_submit": "oerp_custom.overrides.stock_entry.create_tool_registry_records",
        "validate": "oerp_custom.overrides.stock_entry.validate_client_po_cost_center",
    },

    "Item": {
        "validate": [
            "oerp_custom.overrides.item.sync_qty_level_to_reorder",
            "oerp_custom.overrides.item.validate_item_category",
        ],
    },

    "Purchase Receipt": {
        "validate": [
            "oerp_custom.overrides.purchase_receipt.sync_net_amount_display",
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
    },

    "Payment Entry": {
        "before_insert": "oerp_custom.overrides.payment_entry.before_insert_payment_entry",
        "validate": "oerp_custom.overrides.payment_entry.validate_payment_type_locked",
    },

    "Purchase Invoice": {
        "validate": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
    },

    "Request for Quotation": {
        "validate": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
    },

    "Supplier Quotation": {
        "validate": [
            "oerp_custom.overrides.supplier_quotation.validate_no_duplicate_rfq_quotation",
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_procurement_source",
        ],
    },

    "Sales Invoice": {
        # A named Sales Contract must belong to this invoice's own Customer.
        "validate": [
            "oerp_custom.overrides.sales_contract.validate_contract_customer_match",
            "oerp_custom.overrides.sales_contract.validate_invoice_against_contract",
        ],
    },

    "Hiring Receipt": {
        "before_insert": "oerp_custom.overrides.workflow_approval_tracking.set_drafted_by",
        "validate": "oerp_custom.overrides.workflow_approval_tracking.track_workflow_approver",
    },

    "Equipment Register": {
        # hired equipment: mobilization, Equipment Log, Reg No copied to contract / BO / PO rows
        "validate": "oerp_custom.overrides.equipment_register.validate",
        "on_update": "oerp_custom.overrides.equipment_register.on_update",
    },

    "Asset Movement": {
        # hired rows: mobilized Equipment Register entries on a valid contract
        "validate": "oerp_custom.overrides.asset_movement.validate_hired_asset_contract",
        # the register's location / custodian follow the movement
        "on_submit": "oerp_custom.overrides.asset_movement.on_submit",
        "on_cancel": "oerp_custom.overrides.asset_movement.on_cancel",
    },

    "Equipment Timesheet": {
        "before_insert": "oerp_custom.overrides.workflow_approval_tracking.set_drafted_by",
        "validate": "oerp_custom.overrides.workflow_approval_tracking.track_workflow_approver",
    },

    "Blanket Order": {
        "before_insert": "oerp_custom.overrides.blanket_order.before_insert_blanket_order",
        "validate": [
            "oerp_custom.overrides.vendor_contract.validate_blanket_order_link",
            "oerp_custom.overrides.blanket_order.validate_service_type_locked",
            "oerp_custom.overrides.blanket_order.validate_items_for_service_type",
            "oerp_custom.doctype_functions.contract_variation_integration.guard_blanket_order",
			"oerp_custom.doctype_functions.vendor_sq_comparison.validate_blanket_order",
        ],
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_blanket_order",
			"oerp_custom.doctype_functions.vendor_sq_comparison.validate_blanket_order",
        ],
        "before_cancel": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_history_cancellation",
        ],
        "before_update_after_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_history_update",
        ],
    },

    "Vendor Contract": {
        "validate": [
            "oerp_custom.overrides.vendor_contract.validate_items_for_service_type",
            "oerp_custom.overrides.vendor_contract.validate_hiring_fields",
            "oerp_custom.doctype_functions.contract_variation_integration.before_contract_save",
            "oerp_custom.doctype_functions.vendor_contract.set_contract_items_vat",
			"oerp_custom.doctype_functions.vendor_sq_comparison.validate_vendor_contract",
        ],
        "before_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.before_contract_save",
			"oerp_custom.doctype_functions.vendor_sq_comparison.validate_vendor_contract",
        ],
        "on_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.create_blanket_order_on_submit",
            # after oerp_projects' Equipment Register sync: rows without a Reg No get a register too
            "oerp_custom.overrides.equipment_register.sync_hired_registers",
        ],
        "before_cancel": [
            "oerp_custom.overrides.vendor_contract.block_cancel_if_purchase_orders",
            "oerp_custom.doctype_functions.contract_variation_integration.guard_history_cancellation",
        ],
        "on_cancel": "oerp_custom.overrides.vendor_contract.cancel_linked_blanket_orders",
        "before_update_after_submit": [
            "oerp_custom.doctype_functions.contract_variation_integration.guard_history_update",
        ],
        "on_update_after_submit": "oerp_custom.overrides.equipment_register.sync_hired_registers",
    },
    # fleet_ms: Vehicle or Other Equipment (Equipment Register without a fleet)
    "Complaint Maintenance Registration": {
        "validate": "oerp_custom.overrides.complaint_maintenance.validate",
    },
    "Fleet MS Job Card": {
        "validate": "oerp_custom.overrides.complaint_maintenance.validate_job_card",
    },
    "Fleet Meter Reading": {
        "validate": "oerp_custom.overrides.complaint_maintenance.validate_meter_reading",
    },
    "Fleet Maintenance Plan Assignment": {
        "validate": "oerp_custom.overrides.complaint_maintenance.validate_plan_assignment",
    },
    "Fleet Notification": {
        "validate": "oerp_custom.overrides.complaint_maintenance.validate_notification",
    },
	"SQ Comparison": {
	    "before_cancel": "oerp_custom.doctype_functions.vendor_sq_comparison.before_cancel_comparison",
	    "on_cancel": "oerp_custom.doctype_functions.vendor_sq_comparison.clear_cancelled_approval",
	},
}

fixtures = [
    {
        "dt": "Workflow State",
        "filters": [
            ["name", "in", ["Site Manager Approval", "Contract Manager Approval", "Transport Officer Final Approval", "Executed", "Pending for Receipt", "Received", "Pending for Approval", "Approved", "Submitted"]]
        ],
    },
    {
        "dt": "Workflow Action Master",
        "filters": [["name", "in", ["Execute", "Send for Receipt", "Receive", "Send for Approval", "Approve", "Submit"]]],
    },
    {
        "dt": "Workflow",
        "filters": [
            [
                "name",
                "in",
                [
                    "Fleet Hiring Request",
                    "Hiring Contract",
                    "Contract Extension",
                    "Equipment Timesheet",
                    "Hiring Receipt",
                    "Journey Plan",
                    "Stock Entry",
                ],
            ]
        ],
    },
]

# A PO raised from a service Material Request arrives already typed as Service,
# with the Service Type and the PUR-SER series carried across.
# override_whitelisted_methods = {
#     "erpnext.stock.doctype.material_request.material_request.make_purchase_order":
#         "oerp_custom.overrides.service_naming.make_purchase_order",
#     "erpnext.stock.get_item_details.get_item_details":
#         "oerp_custom.overrides.get_item_details_patch.get_item_details",
#     "erpnext.manufacturing.doctype.blanket_order.blanket_order.make_order":
#         "oerp_custom.overrides.purchase_order.make_purchase_order_from_blanket_order",
# }

override_whitelisted_methods = {
    "erpnext.stock.doctype.material_request.material_request.make_purchase_order":
        "oerp_custom.doctype_functions.contract_variation_integration.make_purchase_order",

    "oerp_custom.overrides.service_naming.make_purchase_order":
        "oerp_custom.doctype_functions.contract_variation_integration.make_purchase_order",

    "erpnext.stock.doctype.material_request.material_request.make_purchase_order_based_on_supplier":
        "oerp_custom.doctype_functions.contract_variation_integration.make_purchase_order_based_on_supplier",

    "erpnext.stock.doctype.material_request.material_request.make_request_for_quotation":
        "oerp_custom.doctype_functions.contract_variation_integration.make_request_for_quotation",

    "erpnext.stock.doctype.material_request.material_request.make_supplier_quotation":
        "oerp_custom.doctype_functions.contract_variation_integration.make_supplier_quotation",

    "erpnext.stock.doctype.material_request.material_request.update_status":
        "oerp_custom.doctype_functions.contract_variation_integration.update_material_request_status",

    "oerp_custom.overrides.material_request_contract.make_vendor_contract":
        "oerp_custom.doctype_functions.contract_variation_integration.make_vendor_contract",

    "oerp_custom.overrides.vendor_contract.make_blanket_order":
        "oerp_custom.doctype_functions.contract_variation_integration.make_blanket_order",

    "oerp_custom.overrides.vendor_contract.get_vendor_contract_details":
        "oerp_custom.doctype_functions.contract_variation_integration.get_vendor_contract_details",

    "erpnext.manufacturing.doctype.blanket_order.blanket_order.make_order":
        "oerp_custom.doctype_functions.contract_variation_integration.make_purchase_order_from_blanket_order",

    "oerp_custom.overrides.purchase_order.make_purchase_order_from_blanket_order":
        "oerp_custom.doctype_functions.contract_variation_integration.make_purchase_order_from_blanket_order",

    "oerp_custom.queries.get_contract_item_details":
        "oerp_custom.doctype_functions.contract_variation_queries.get_contract_item_details",

    "oerp_custom.queries.get_contract_item_rate":
        "oerp_custom.doctype_functions.contract_variation_queries.get_contract_item_rate",

    "erpnext.controllers.accounts_controller.update_child_qty_rate":
        "oerp_custom.doctype_functions.contract_variation_integration.update_child_qty_rate",

    "erpnext.stock.get_item_details.get_item_details":
        "oerp_custom.overrides.get_item_details_patch.get_item_details",

	"purchase_addons.purchase_addons.doctype.sq_comparison.sq_comparison.make_purchase_order":
	    "oerp_custom.doctype_functions.vendor_sq_comparison.block_comparison_po",

	"purchase_addons.purchase_addons.doctype.sq_comparison.sq_comparison.get_items_from_sq_comparison":
	    "oerp_custom.doctype_functions.vendor_sq_comparison.block_get_comparison_items",

	"erpnext.buying.doctype.supplier_quotation.supplier_quotation.make_purchase_order":
	    "oerp_custom.doctype_functions.vendor_sq_comparison.block_direct_sq_po",
}

extend_doctype_class = {
    'Purchase Order': [
	    'oerp_custom.doctype_functions.contract_variation_integration.PurchaseOrderVariationMixin',
        "oerp_custom.doctype_functions.company_naming.CompanyNamingMixin",
    ],
    'Blanket Order': ['oerp_custom.overrides.blanket_order.BlanketOrderHiringMixin'],
    'Purchase Invoice': ['oerp_custom.overrides.purchase_invoice.PurchaseInvoiceDirectMixin'],
    'Complaint Maintenance Registration': ['oerp_custom.overrides.complaint_maintenance.ComplaintMaintenanceEquipmentMixin'],
    'Fleet Maintenance Plan Assignment': ['oerp_custom.overrides.complaint_maintenance.FleetMaintenancePlanAssignmentEquipmentMixin'],
	"Vendor Contract": ["oerp_custom.doctype_functions.company_naming.CompanyNamingMixin"],
}

scheduler_events = {
    "daily": [
        "oerp_custom.overrides.equipment_certificate.notify_expiring_certificates",
        "oerp_custom.oerp_custom.doctype.crew_transfer.crew_transfer.update_crew_transfers",
    ],
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "oerp_custom/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "oerp_custom.utils.jinja_methods",
# 	"filters": "oerp_custom.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "oerp_custom.install.before_install"
# after_install = "oerp_custom.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "oerp_custom.uninstall.before_uninstall"
# after_uninstall = "oerp_custom.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "oerp_custom.utils.before_app_install"
# after_app_install = "oerp_custom.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "oerp_custom.utils.before_app_uninstall"
# after_app_uninstall = "oerp_custom.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "oerp_custom.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "oerp_custom.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"oerp_custom.tasks.all"
# 	],
# 	"daily": [
# 		"oerp_custom.tasks.daily"
# 	],
# 	"hourly": [
# 		"oerp_custom.tasks.hourly"
# 	],
# 	"weekly": [
# 		"oerp_custom.tasks.weekly"
# 	],
# 	"monthly": [
# 		"oerp_custom.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "oerp_custom.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "oerp_custom.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "oerp_custom.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "oerp_custom.task.get_dashboard_data"
# }
override_doctype_dashboards = {
	"Purchase Order": "oerp_custom.overrides.purchase_order.get_dashboard_data",
}

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["oerp_custom.utils.before_request"]
# after_request = ["oerp_custom.utils.after_request"]

# Job Events
# ----------
# before_job = ["oerp_custom.utils.before_job"]
# after_job = ["oerp_custom.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"oerp_custom.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


after_migrate = [
    'oerp_custom.oerp_custom.custom_dt.contract_variation_fields.sync_contract_variation_fields',
    'oerp_custom.overrides.vendor_contract.ensure_blanket_order_fields',
    'oerp_custom.overrides.complaint_maintenance.setup_complaint_maintenance_fields',
	"oerp_custom.overrides.blanket_order_rows.backfill_existing_orders",
	"oerp_custom.oerp_custom.custom_dt.vendor_sq_comparison_custom_fields.execute",
]