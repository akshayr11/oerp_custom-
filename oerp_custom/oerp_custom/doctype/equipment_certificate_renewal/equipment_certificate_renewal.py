# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from oerp_custom.overrides.equipment_certificate import compute_expiry_date, compute_status, set_overall_status


class EquipmentCertificateRenewal(Document):
	"""Renews certificates of one equipment: each row is a certificate type of the equipment's
	Equipment Certificate, whose row gets the new dates (and number) on submit."""

	def validate(self):
		certificate = frappe.db.get_value("Equipment Certificate", {"equipment": self.equipment})
		if not certificate:
			frappe.throw(
				_("{0} has no Equipment Certificate").format(frappe.bold(self.equipment_name or self.equipment))
			)
		current = self.get_current_rows(certificate)

		seen = set()
		for row in self.get("renewals") or []:
			if row.certificate_type in seen:
				frappe.throw(_("Row {0}: {1} is renewed twice").format(row.idx, frappe.bold(row.certificate_type)))
			seen.add(row.certificate_type)
			if row.certificate_type not in current:
				frappe.throw(
					_("Row {0}: {1} is not a certificate of {2}. Add it to Equipment Certificate {3} first.").format(
						row.idx, frappe.bold(row.certificate_type), frappe.bold(self.equipment_name or self.equipment), certificate
					)
				)
			row.equipment_certificate = certificate
			if self.docstatus == 0:
				row.previous_issue_date = current[row.certificate_type].issue_date
				row.previous_expiry_date = current[row.certificate_type].expiry_date

			if not row.new_expiry_date:
				row.new_expiry_date = compute_expiry_date(row.certificate_type, row.new_issue_date)
			if row.new_issue_date and row.new_expiry_date and getdate(row.new_expiry_date) < getdate(row.new_issue_date):
				frappe.throw(_("Row {0}: New Expiry Date cannot be before New Issue Date.").format(row.idx))

	@staticmethod
	def get_current_rows(certificate):
		return {
			d.certificate_type: d
			for d in frappe.get_all(
				"Equipment Certificate Detail",
				filters={"parent": certificate, "parenttype": "Equipment Certificate"},
				fields=["name", "certificate_type", "issue_date", "expiry_date"],
			)
		}

	def on_submit(self):
		"""Submitting is the renewal: the new dates (and number) go onto the certificate's row,
		for all the rows of this renewal in the same transaction."""
		certificate = frappe.get_doc("Equipment Certificate", self.renewals[0].equipment_certificate)
		for row in self.renewals:
			for cert_row in certificate.certificates:
				if cert_row.certificate_type == row.certificate_type:
					cert_row.issue_date = row.new_issue_date
					cert_row.expiry_date = row.new_expiry_date
					if row.certificate_number:
						cert_row.certificate_number = row.certificate_number
		certificate.flags.ignore_permissions = True
		certificate.save()

	def on_cancel(self):
		"""The certificates keep the dates this renewal set (a later renewal may have moved them on
		already); cancelling only removes the record from the history."""
		pass
