import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
	"""Company on the Sales Contracts made before the field existed, and the company abbreviation
	(.ABBR.) at the start of a naming series set from Customize Form."""
	if not frappe.db.has_column("Sales Contract", "company"):
		return

	only_company = frappe.get_all("Company", pluck="name")
	only_company = only_company[0] if len(only_company) == 1 else None
	default_company = frappe.db.get_single_value("Global Defaults", "default_company")
	for name in frappe.get_all("Sales Contract", filters={"company": ("is", "not set")}, pluck="name"):
		# the company of its invoices, else the only / default company
		company = (
			frappe.db.get_value(
				"Sales Invoice", {"custom_sales_contract_number": name, "docstatus": ("<", 2)}, "company"
			)
			if frappe.db.has_column("Sales Invoice", "custom_sales_contract_number")
			else None
		) or only_company or default_company
		if company:
			frappe.db.set_value("Sales Contract", name, "company", company, update_modified=False)
			print(f"Sales Contract {name}: company {company}")

	current = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "Sales Contract", "field_name": "naming_series", "property": "options"},
		"value",
	)
	if current:
		abbrs = sorted({a for a in frappe.get_all("Company", pluck="abbr") if a}, key=len, reverse=True)
		series = []
		for line in current.split("\n"):
			line = line.strip()
			if not line:
				continue
			if not line.startswith(".ABBR."):
				abbr = next((a for a in abbrs if line.startswith(a + "-")), None)
				line = ".ABBR.-" + (line[len(abbr) + 1 :] if abbr else line.lstrip("-"))
			if line not in series:
				series.append(line)
		if "\n".join(series) != current:
			make_property_setter(
				"Sales Contract", "naming_series", "options", "\n".join(series), "Text", validate_fields_for_doctype=False
			)
