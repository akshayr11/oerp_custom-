# # Copyright (c) 2026, akshay and contributors
# # For license information, please see license.txt
#
# import frappe
# from frappe import _
# from frappe.model.document import Document
# from frappe.utils import getdate
#
# from oerp_custom.overrides.equipment_certificate import compute_expiry_date, compute_status, set_overall_status
#
#
# class EquipmentCertificateRenewal(Document):
# 	"""Renews certificates of one equipment: each row is a certificate type of the equipment's
# 	Equipment Certificate, whose row gets the new dates (and number) on submit."""
#
# 	def validate(self):
# 		certificate = frappe.db.get_value("Equipment Certificate", {"equipment": self.equipment})
# 		if not certificate:
# 			frappe.throw(
# 				_("{0} has no Equipment Certificate").format(frappe.bold(self.equipment_name or self.equipment))
# 			)
# 		current = self.get_current_rows(certificate)
#
# 		seen = set()
# 		for row in self.get("renewals") or []:
# 			if row.certificate_type in seen:
# 				frappe.throw(_("Row {0}: {1} is renewed twice").format(row.idx, frappe.bold(row.certificate_type)))
# 			seen.add(row.certificate_type)
# 			if row.certificate_type not in current:
# 				frappe.throw(
# 					_("Row {0}: {1} is not a certificate of {2}. Add it to Equipment Certificate {3} first.").format(
# 						row.idx, frappe.bold(row.certificate_type), frappe.bold(self.equipment_name or self.equipment), certificate
# 					)
# 				)
# 			row.equipment_certificate = certificate
# 			if self.docstatus == 0:
# 				row.previous_issue_date = current[row.certificate_type].issue_date
# 				row.previous_expiry_date = current[row.certificate_type].expiry_date
#
# 			if not row.new_expiry_date:
# 				row.new_expiry_date = compute_expiry_date(row.certificate_type, row.new_issue_date)
# 			if row.new_issue_date and row.new_expiry_date and getdate(row.new_expiry_date) < getdate(row.new_issue_date):
# 				frappe.throw(_("Row {0}: New Expiry Date cannot be before New Issue Date.").format(row.idx))
#
# 	@staticmethod
# 	def get_current_rows(certificate):
# 		return {
# 			d.certificate_type: d
# 			for d in frappe.get_all(
# 				"Equipment Certificate Detail",
# 				filters={"parent": certificate, "parenttype": "Equipment Certificate"},
# 				fields=["name", "certificate_type", "issue_date", "expiry_date"],
# 			)
# 		}
#
# 	def on_submit(self):
# 		"""Submitting is the renewal: the new dates (and number) go onto the certificate's row,
# 		for all the rows of this renewal in the same transaction."""
# 		certificate = frappe.get_doc("Equipment Certificate", self.renewals[0].equipment_certificate)
# 		for row in self.renewals:
# 			for cert_row in certificate.certificates:
# 				if cert_row.certificate_type == row.certificate_type:
# 					cert_row.issue_date = row.new_issue_date
# 					cert_row.expiry_date = row.new_expiry_date
# 					if row.certificate_number:
# 						cert_row.certificate_number = row.certificate_number
# 		certificate.flags.ignore_permissions = True
# 		certificate.save()
#
# 	def on_cancel(self):
# 		"""The certificates keep the dates this renewal set (a later renewal may have moved them on
# 		already); cancelling only removes the record from the history."""
# 		pass

# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from oerp_custom.overrides.equipment_certificate import (
    compute_expiry_date
)


class EquipmentCertificateRenewal(Document):

    def validate(self):
        certificate = self.get_certificate()

        self.equipment_certificate = certificate.name
        self.equipment = certificate.equipment
        self.equipment_name = certificate.equipment_name
        self.vehicle_number = certificate.vehicle_number

        current = {
            row.certificate_type: row
            for row in certificate.certificates
        }

        previous = self.get_doc_before_save()

        previous_rows = {
            row.name: row
            for row in previous.renewals
        } if previous else {}

        seen = set()

        for row in self.renewals:

            if row.certificate_type in seen:
                frappe.throw(
                    _("Row {0}: {1} is renewed twice.").format(
                        row.idx,
                        frappe.bold(row.certificate_type)
                    )
                )

            seen.add(row.certificate_type)

            cert_row = current.get(row.certificate_type)

            if not cert_row:
                frappe.throw(
                    _("Row {0}: Certificate Type {1} does not exist in {2}.")
                    .format(
                        row.idx,
                        row.certificate_type,
                        certificate.name
                    )
                )

            row.equipment_certificate = certificate.name

            old_row = previous_rows.get(row.name)

            if (
                old_row
                and old_row.certificate_type == row.certificate_type
                and old_row.equipment_certificate == certificate.name
            ):
                row.previous_issue_date = old_row.previous_issue_date
                row.previous_expiry_date = old_row.previous_expiry_date
            else:
                row.previous_issue_date = cert_row.issue_date
                row.previous_expiry_date = cert_row.expiry_date

            if not row.new_issue_date:
                frappe.throw(
                    _("Row {0}: New Issue Date is required.").format(
                        row.idx
                    )
                )

            if not row.new_expiry_date:
                row.new_expiry_date = compute_expiry_date(
                    row.certificate_type,
                    row.new_issue_date
                )

            if not row.new_expiry_date:
                frappe.throw(
                    _("Row {0}: New Expiry Date is required.").format(
                        row.idx
                    )
                )

            if getdate(row.new_expiry_date) < getdate(row.new_issue_date):
                frappe.throw(
                    _("Row {0}: New Expiry Date cannot be before New Issue Date.")
                    .format(row.idx)
                )

    def get_certificate(self):
        certificate = self.equipment_certificate

        # Support renewal drafts created before the new Link field.
        if not certificate and self.equipment:
            certificates = frappe.get_all(
                "Equipment Certificate",
                filters={
                    "equipment": self.equipment,
                    "vehicle_number": self.vehicle_number or ""
                },
                pluck="name"
            )

            if len(certificates) > 1:
                frappe.throw(
                    _("More than one certificate matches. Please select the Equipment Certificate.")
                )

            if certificates:
                certificate = certificates[0]

        if not certificate:
            frappe.throw(_("Please select an Equipment Certificate."))

        doc = frappe.get_doc(
            "Equipment Certificate",
            certificate
        )

        doc.check_permission("read")

        return doc

    def on_submit(self):
        # Lock the certificate during renewal to prevent overlapping renewals.
        frappe.db.sql(
            """
            SELECT name
            FROM `tabEquipment Certificate`
            WHERE name = %s
            FOR UPDATE
            """,
            self.equipment_certificate
        )

        certificate = self.get_certificate()

        current = {
            row.certificate_type: row
            for row in certificate.certificates
        }

        renewed_rows = {}

        for row in self.renewals:
            cert_row = current.get(row.certificate_type)

            if not cert_row:
                frappe.throw(
                    _("Certificate Type {0} no longer exists.")
                    .format(row.certificate_type)
                )

            if (
                str(cert_row.issue_date or "")
                != str(row.previous_issue_date or "")
                or str(cert_row.expiry_date or "")
                != str(row.previous_expiry_date or "")
            ):
                frappe.throw(
                    _(
                        "Certificate {0} has already been updated. "
                        "Please create a new Renewal."
                    ).format(row.certificate_type)
                )

            cert_row.issue_date = row.new_issue_date
            cert_row.expiry_date = row.new_expiry_date

            if row.certificate_number:
                cert_row.certificate_number = row.certificate_number

            renewed_rows[cert_row.name] = str(
                getdate(row.new_expiry_date)
            )

        # Allow only the specific expiry changes made by this renewal.
        previous_renewal = frappe.flags.equipment_certificate_renewal

        frappe.flags.equipment_certificate_renewal = {
            "certificate": certificate.name,
            "rows": renewed_rows
        }

        try:
            certificate.save(ignore_permissions=True)
        finally:
            frappe.flags.equipment_certificate_renewal = previous_renewal

    def on_cancel(self):
        # Preserve the original cancellation behaviour.
        pass