# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

# line items priced other than Fixed carry a Contingency on the contract
CONTINGENCY_PRICE_BASES = ("Reimbursable", "Cost-Plus", "Price Book")

# Yes/No option -> the fields that belong to it (cleared when it is No)
DEPENDENT_FIELDS = {
	"wht_applicable": ("wht_rate",),
	"training_levy_applicable": ("training_levy_rate",),
	"pbg_applicable": ("pbg_amount", "pbg_attachment", "pbg_attached"),
	"abg_applicable": ("abg_amount", "abg_percentage", "abg_attachment", "abg_attached"),
	"volume_discount_applicable": ("volume_discount_rate",),
	"ld_applicable": ("ld_terms",),
	"insurance_required": ("insurance_by", "insurance_amount", "insurance_copy"),
	"retention_applicable": ("retention_percentage", "retention_release_conditions"),
}


class VendorContract(Document):
	def validate(self):
		self.validate_operational_hours()
		self.clear_unused_terms()
		self.validate_commercial_terms()
		self.validate_accounting()
		if not self.has_contingency_items():
			self.contingency = 0

	def on_submit(self):
		# WHT Applicable = Yes: the rate's Tax Withholding Category goes on the supplier
		from oerp_custom.overrides.vendor_contract_wht import set_supplier_wht

		set_supplier_wht(self)

	def before_update_after_submit(self):
		self.validate_operational_hours()

	def validate_operational_hours(self):
		# Equipment Timesheet splits each day at this: above = OT, below = Breakdown
		if self.get("service_type") == "Hiring" and flt(self.total_operational_hours) <= 0:
			frappe.throw(
				_("Set Total Operational Hours (normal hours per day) for a Hiring contract."),
				title=_("Total Operational Hours"),
			)

	def is_yes(self, fieldname):
		return self.get(fieldname) == "Yes"

	def clear_unused_terms(self):
		for option, fields in DEPENDENT_FIELDS.items():
			if not self.is_yes(option):
				for fieldname in fields:
					self.set(fieldname, 0 if self.meta.get_field(fieldname).fieldtype in ("Check", "Currency", "Percent") else None)
		if self.is_yes("abg_applicable"):
			if self.abg_basis == "Percentage":
				self.abg_amount = 0
			else:
				self.abg_percentage = 0

	def validate_commercial_terms(self):
		def required(condition, message):
			if condition:
				frappe.throw(message, title=_("Additional Details"))

		def percent(fieldname, label):
			value = flt(self.get(fieldname))
			required(value <= 0 or value > 100, _("{0} must be more than 0 and at most 100%.").format(label))

		if self.is_yes("wht_applicable"):
			percent("wht_rate", _("WHT Rate"))
		if self.is_yes("training_levy_applicable"):
			percent("training_levy_rate", _("Rate of Training Levy"))
		if self.is_yes("volume_discount_applicable"):
			percent("volume_discount_rate", _("Discount Rate"))
		if self.is_yes("retention_applicable"):
			percent("retention_percentage", _("Retention Percentage"))
			required(not self.retention_release_conditions, _("Enter the Retention Release Conditions."))
		if self.is_yes("ld_applicable"):
			required(not self.ld_terms, _("Enter the LD amount / rate."))

		if self.is_yes("pbg_applicable"):
			required(flt(self.pbg_amount) <= 0, _("Enter the PBG Amount."))
			required(not self.pbg_attachment, _("Attach the PBG document."))
			required(not cint(self.pbg_attached), _("Tick 'I confirm the PBG has been attached'."))

		if self.is_yes("abg_applicable"):
			if self.abg_basis == "Percentage":
				percent("abg_percentage", _("Advance Percentage"))
			else:
				required(flt(self.abg_amount) <= 0, _("Enter the Advance Amount."))
			required(not self.abg_attachment, _("Attach the ABG document."))
			required(not cint(self.abg_attached), _("Tick 'I confirm the ABG has been attached'."))

		if self.is_yes("insurance_required"):
			required(not self.insurance_by, _("Select who provides the insurance (Company / Contractor)."))
			required(flt(self.insurance_amount) <= 0, _("Enter the Insurance Amount."))
			required(not self.insurance_copy, _("Attach a copy of the insurance."))

	def validate_accounting(self):
		if self.gl_account:
			account = frappe.db.get_value("Account", self.gl_account, ["company", "is_group"], as_dict=True)
			if not account or account.company != self.company or account.is_group:
				frappe.throw(_("GL Account {0} must be a ledger account of {1}.").format(frappe.bold(self.gl_account), self.company))
		if self.wbs:
			project_company = frappe.db.get_value("Project", self.wbs, "company")
			if project_company and project_company != self.company:
				frappe.throw(_("Project {0} belongs to {1}, not {2}.").format(frappe.bold(self.wbs), project_company, self.company))

	def has_contingency_items(self):
		return any(row.price_basis in CONTINGENCY_PRICE_BASES for row in self.vendor_contract_items_table)


def get_data():
	return {
		"fieldname": "vendor_contract",
		"transactions": [
			{"label": _("Purchasing"), "items": ["Blanket Order"]},
		],
	}
