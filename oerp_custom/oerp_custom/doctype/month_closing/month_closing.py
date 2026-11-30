# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from oerp_custom.overrides.month_closing import clear_cache, get_month_dates


class MonthClosing(Document):
	def validate(self):
		self.from_date, self.to_date = get_month_dates(self.month, self.year)
		self.validate_documents()
		self.validate_duplicate()

	def validate_documents(self):
		seen = set()
		for row in self.closed_documents:
			if row.document_type in seen:
				frappe.throw(_("Row {0}: {1} is entered twice").format(row.idx, row.document_type))
			seen.add(row.document_type)
			if not frappe.get_meta(row.document_type).is_submittable:
				frappe.throw(_("Row {0}: {1} is not a submittable document").format(row.idx, row.document_type))

	def validate_duplicate(self):
		existing = frappe.db.get_value(
			"Month Closing",
			{
				"company": self.company,
				"month": self.month,
				"year": self.year,
				"docstatus": ("<", 2),
				"name": ("!=", self.name),
			},
		)
		if existing:
			frappe.throw(
				_("{0} {1} is already closed for {2} in {3}. Cancel it or add the documents there.").format(
					self.month, self.year, self.company, frappe.bold(existing)
				),
				title=_("Month Already Closed"),
			)

	def on_submit(self):
		clear_cache()

	def on_cancel(self):
		clear_cache()
