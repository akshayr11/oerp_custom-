import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


CUSTOM_FIELDS = {
	"Vendor Contract": [
		{
			"fieldname": "custom_supplier_quotation",
			"label": "Supplier Quotation",
			"fieldtype": "Link",
			"options": "Supplier Quotation",
			"insert_after": "material_request",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_request_for_quotation",
			"label": "Request for Quotation",
			"fieldtype": "Link",
			"options": "Request for Quotation",
			"insert_after": "custom_supplier_quotation",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
	],
	"Vendor Contract Items Table": [
		{
			"fieldname": "custom_supplier_quotation_item",
			"label": "Supplier Quotation Item",
			"fieldtype": "Data",
			"insert_after": "item_description",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_material_request_item",
			"label": "Source Material Request Item",
			"fieldtype": "Data",
			"insert_after": "custom_supplier_quotation_item",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_cost_center",
			"label": "Cost Center",
			"fieldtype": "Link",
			"options": "Cost Center",
			"insert_after": "custom_material_request_item",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
	],
	"Blanket Order": [
		{
			"fieldname": "custom_supplier_quotation",
			"label": "Supplier Quotation",
			"fieldtype": "Link",
			"options": "Supplier Quotation",
			"insert_after": "custom_vendor_contract",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_material_request",
			"label": "Material Request",
			"fieldtype": "Link",
			"options": "Material Request",
			"insert_after": "custom_supplier_quotation",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_contract_currency",
			"label": "Contract Currency",
			"fieldtype": "Link",
			"options": "Currency",
			"insert_after": "custom_material_request",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
	],
	"Blanket Order Item": [
		{
			"fieldname": "custom_supplier_quotation_item",
			"label": "Supplier Quotation Item",
			"fieldtype": "Data",
			"insert_after": "item_code",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_material_request_item",
			"label": "Source Material Request Item",
			"fieldtype": "Data",
			"insert_after": "custom_supplier_quotation_item",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "custom_vendor_contract_item",
			"label": "Vendor Contract Item",
			"fieldtype": "Data",
			"insert_after": "custom_material_request_item",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
	],
	"Purchase Order Item": [
		{
			"fieldname": "custom_request_for_quotation",
			"label": "Request for Quotation",
			"fieldtype": "Link",
			"options": "Request for Quotation",
			"insert_after": "supplier_quotation",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
		},
	],
}


def execute():
	if not frappe.db.exists("DocType", "SQ Comparison"):
		return

	create_custom_fields(CUSTOM_FIELDS, update=True)