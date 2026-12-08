# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from oerp_custom.overrides.equipment_certificate import compute_expiry_date, compute_status, set_overall_status


class EquipmentCertificate(Document):
	"""One per equipment; its certificates are the rows of the Certificates table."""

	def validate(self):
		self.validate_one_per_equipment()
		seen = {}
		for row in self.certificates:
			if row.certificate_type in seen:
				frappe.throw(
					_("Row {0}: {1} is already in row {2}. Renew it instead of adding it again.").format(
						row.idx, frappe.bold(row.certificate_type), seen[row.certificate_type]
					)
				)
			seen[row.certificate_type] = row.idx
			if not row.expiry_date:
				row.expiry_date = compute_expiry_date(row.certificate_type, row.issue_date)
			if row.issue_date and row.expiry_date and getdate(row.expiry_date) < getdate(row.issue_date):
				frappe.throw(_("Row {0}: Expiry Date cannot be before Issue Date").format(row.idx))
			row.status = compute_status(row.expiry_date)
		set_overall_status(self)

	def validate_one_per_equipment(self):
		"""One certificate per physical unit: equipment (Item) plus Registration
		No -- a hired Item can cover more than one truck, each with its own
		Registration No and so its own certificate set.
		"""
		other = frappe.db.get_value(
			"Equipment Certificate",
			{
				"equipment": self.equipment,
				"vehicle_number": self.vehicle_number or "",
				"name": ("!=", self.name),
			},
		)
		if other:
			label = self.equipment_name or self.equipment
			if self.vehicle_number:
				label = f"{label} ({self.vehicle_number})"
			frappe.throw(
				_("{0} already has Equipment Certificate {1}. Add the certificate as a row there.").format(
					frappe.bold(label), frappe.get_desk_link("Equipment Certificate", other)
				),
				title=_("Equipment Certificate Exists"),
			)
