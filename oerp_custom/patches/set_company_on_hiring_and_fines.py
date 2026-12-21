import frappe


def execute():
	"""Company on the Equipment Timesheets, Hiring Receipts and Employee Fines made before the field."""
	from oerp_custom.overrides.hiring_receipt import get_company

	for doctype in ("Equipment Timesheet", "Hiring Receipt"):
		for doc in frappe.get_all(
			doctype, filters={"company": ("is", "not set")}, fields=["name", "hiring_contract", "purchase_order"]
		):
			company = get_company(hiring_contract=doc.hiring_contract, purchase_order=doc.purchase_order)
			set_company(doctype, doc.name, company)

	for doc in frappe.get_all("Employee Fines", filters={"company": ("is", "not set")}, fields=["name", "employee"]):
		set_company("Employee Fines", doc.name, frappe.db.get_value("Employee", doc.employee, "company"))


def set_company(doctype, name, company):
	if company:
		frappe.db.set_value(doctype, name, "company", company, update_modified=False)
