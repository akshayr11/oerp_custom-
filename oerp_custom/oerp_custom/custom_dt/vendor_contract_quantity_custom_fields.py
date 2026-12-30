"""Quantity restriction custom fields for Vendor Contracts and Blanket Orders."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


CUSTOM_FIELDS = {
	"Vendor Contract": [
		{
			"fieldname": "custom_quantity_restriction",
			"label": "Quantity Restriction",
			"fieldtype": "Select",
			"options": "Qty Restriction\nNo Qty Restriction",
			"default": "Qty Restriction",
			"insert_after": "service_type",
			"module": "Oerp Custom",
			"reqd": 1,
		},
	],
	"Blanket Order": [
		{
			"fieldname": "custom_quantity_restriction",
			"label": "Quantity Restriction",
			"fieldtype": "Select",
			"options": "Qty Restriction\nNo Qty Restriction",
			"default": "Qty Restriction",
			"insert_after": "custom_vendor_contract",
			"module": "Oerp Custom",
			"read_only": 1,
		},
	],
	"Material Request": [
		{
			"fieldname": "custom_quantity_restriction",
			"label": "Quantity Restriction",
			"fieldtype": "Select",
			"options": "Qty Restriction\nNo Qty Restriction",
			"default": "Qty Restriction",
			"insert_after": "custom_previous_vendor_contract",
			"module": "Oerp Custom",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "eval:doc.custom_is_contract_variation",
		},
	],
}


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
