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
		self.validate_unlock_sequence()

	def before_insert(self):
		if not self.closed_documents:
			for row in self.get_doctypes_for_closing():
				self.append("closed_documents", row)

	def validate_documents(self):
		# One Month Closing per Company/Month/Year: autoname already makes a second
		# one collide at the DB level, with Frappe's own "already exists" message.
		seen = set()
		for row in self.closed_documents:
			if row.document_type in seen:
				frappe.throw(_("Row {0}: {1} is entered twice").format(row.idx, row.document_type))
			seen.add(row.document_type)

	def validate_unlock_sequence(self):
		"""Reopening (Disabled checked) is blocked while any later month for this
		Company is still locked -- months must be reopened newest-first, same as
		they're meant to be closed oldest-first.
		"""
		if self.is_new() or not self.disabled or not self.has_value_changed("disabled"):
			return

		later = frappe.db.get_value(
			"Month Closing",
			{"company": self.company, "disabled": 0, "from_date": (">", self.from_date), "name": ("!=", self.name)},
			["name", "month", "year"],
			as_dict=True,
			order_by="from_date desc",
		)
		if later:
			frappe.throw(
				_("{0} is still locked for {1} {2}. Unlock it first before reopening {3} {4}.").format(
					frappe.get_desk_link("Month Closing", later.name), later.month, later.year, self.month, self.year
				),
				title=_("Close Later Months First"),
			)

	@frappe.whitelist()
	def get_doctypes_for_closing(self):
		return [{"document_type": doctype, "closed": 1} for doctype in frappe.get_hooks("period_closing_doctypes")]

	def on_update(self):
		clear_cache()

	def on_trash(self):
		clear_cache()
