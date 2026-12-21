# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class EmployeeFines(Document):
	def validate(self):
		self.validate_company()

	def validate_company(self):
		if not self.employee:
			return
		employee_company = frappe.db.get_value("Employee", self.employee, "company")
		if not self.company:
			self.company = employee_company
		elif self.company != employee_company:
			frappe.throw(
				_("Employee {0} belongs to {1}, not {2}.").format(
					frappe.bold(self.employee_name or self.employee),
					frappe.bold(employee_company),
					frappe.bold(self.company),
				)
			)
