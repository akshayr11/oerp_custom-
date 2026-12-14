# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr

from oerp_custom.overrides.month_closing import CLOSABLE_DOCTYPES, clear_cache, get_month_dates

TRANSACTION_CLOSING_ROLE = "Transaction Closing"


class MonthClosing(Document):
	def validate(self):
		self.from_date, self.to_date = get_month_dates(self.month, self.year)
		self.validate_documents()
		self.validate_locked()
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
		if self.is_new():
			return
		before = self.get_doc_before_save()
		if before and before.locked and not self.locked:
			self.validate_no_later_closed_month()
		if not self.disabled or not self.has_value_changed("disabled"):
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

	def validate_no_later_closed_month(self):
		"""Unlocking (Lock unchecked) is blocked while any later month for this Company is
		still closed (not Disabled) or locked -- e.g. November can't be unlocked while
		December is closed. Unlock / reopen the later months first, newest-first."""
		later = frappe.db.sql(
			"""
			select name, month, year, locked
			from `tabMonth Closing`
			where company = %(company)s and from_date > %(from_date)s and name != %(name)s
				and (disabled = 0 or locked = 1)
			order by from_date desc
			limit 1
			""",
			{"company": self.company, "from_date": self.from_date, "name": self.name},
			as_dict=True,
		)
		if later:
			later = later[0]
			frappe.throw(
				_("{0} {1} cannot be unlocked because the later month {2} ({3} {4}) is still {5}. Unlock or reopen {3} {4} first.").format(
					self.month,
					self.year,
					frappe.get_desk_link("Month Closing", later.name),
					later.month,
					later.year,
					_("locked") if later.locked else _("closed"),
				),
				title=_("Later Month Is Closed"),
			)

	def validate_locked(self):
		"""Once Locked is checked and saved, the document is frozen: nobody can
		change anything, including the Transaction Closing role -- that role alone
		may still uncheck Locked and edit Remarks; every other field stays as it
		was. Enforced here (not just permlevel) because it has
		to key off the document's own current value, not a fixed per-field
		permission.
		"""
		if self.is_new():
			return

		before = self.get_doc_before_save()
		if not before or not before.locked:
			return

		desk_link = frappe.get_desk_link("Month Closing", self.name)

		if TRANSACTION_CLOSING_ROLE not in frappe.get_roles():
			frappe.throw(
				_("{0} is locked. Only the Transaction Closing role can unlock it.").format(desk_link),
				frappe.PermissionError,
				title=_("Locked"),
			)

		# cstr: the form sends "" for an empty Remarks / Exempted Role where the saved doc has None
		# Remarks stays editable for this role (e.g. the reason for unlocking)
		other_fields = ("company", "month", "year", "disabled", "exempted_role")
		sig = lambda rows: sorted((cstr(row.document_type), cint(row.closed)) for row in rows)
		if any(cstr(self.get(f)).strip() != cstr(before.get(f)).strip() for f in other_fields) or sig(
			self.closed_documents
		) != sig(before.closed_documents):
			frappe.throw(
				_("{0} is locked. Only Lock and Remarks can be changed; uncheck Lock and save before changing anything else.").format(desk_link),
				title=_("Locked"),
			)

	@frappe.whitelist()
	def get_doctypes_for_closing(self):
		return [{"document_type": doctype, "closed": 1} for doctype in CLOSABLE_DOCTYPES]

	def on_update(self):
		clear_cache()

	def on_trash(self):
		clear_cache()
