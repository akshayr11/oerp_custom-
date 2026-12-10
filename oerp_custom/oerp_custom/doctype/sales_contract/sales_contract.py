# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

from frappe.model.document import Document
from frappe.utils import flt


class SalesContract(Document):
	def validate(self):
		self.contract_value = sum(flt(row.qty) * flt(row.rate) for row in self.sales_contract_items_table)
