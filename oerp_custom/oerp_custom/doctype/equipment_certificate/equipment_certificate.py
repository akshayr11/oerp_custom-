# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from oerp_custom.overrides.equipment_certificate import compute_expiry_date, compute_status, set_overall_status, get_equipment_register_details


class EquipmentCertificate(Document):
    """One per equipment; its certificates are the rows of the Certificates table."""

    def validate_old(self):
        self.set_equipment_details()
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

    def validate(self):
        self.set_equipment_details()
        self.validate_one_per_equipment()
        self.validate_expiry_dates()

        seen = {}

        for row in self.certificates:

            if row.certificate_type in seen:
                frappe.throw(
                    _("Row {0}: {1} is already in row {2}. Renew it instead of adding it again.")
                    .format(
                        row.idx,
                        frappe.bold(row.certificate_type),
                        seen[row.certificate_type]
                    )
                )

            seen[row.certificate_type] = row.idx

            if not row.expiry_date:
                row.expiry_date = compute_expiry_date(
                    row.certificate_type,
                    row.issue_date
                )

            if (
                    row.issue_date
                    and row.expiry_date
                    and getdate(row.expiry_date) < getdate(row.issue_date)
            ):
                frappe.throw(
                    _("Row {0}: Expiry Date cannot be before Issue Date.")
                    .format(row.idx)
                )

            row.status = compute_status(row.expiry_date)

        set_overall_status(self)

    def validate_one_per_equipment1(self):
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

    def validate_one_per_equipment(self):
        filters = {
            "name": ("!=", self.name)
        }

        if self.equipment_register:
            other = frappe.db.get_value(
                "Equipment Certificate",
                {
                    **filters,
                    "equipment_register": self.equipment_register
                }
            )

            if not other:
                source = frappe.db.get_value(
                    "Equipment Register",
                    self.equipment_register,
                    "equipment_source"
                )

                if source == "Hired":
                    # The same physical unit may appear in multiple contracts.
                    other = frappe.db.get_value(
                        "Equipment Certificate",
                        {
                            **filters,
                            "equipment": self.equipment,
                            "vehicle_number": self.vehicle_number or ""
                        }
                    )
                else:
                    # Check for an older certificate not yet linked to the register.
                    other = frappe.db.get_value(
                        "Equipment Certificate",
                        {
                            **filters,
                            "equipment": self.equipment,
                            "vehicle_number": self.vehicle_number or "",
                            "equipment_register": ["is", "not set"]
                        }
                    )

        else:
            other = frappe.db.get_value(
                "Equipment Certificate",
                {
                    **filters,
                    "equipment": self.equipment,
                    "vehicle_number": self.vehicle_number or ""
                }
            )

        if other:
            label = self.equipment_name or self.equipment

            frappe.throw(
                _(
                    "{0} already has Equipment Certificate {1}. "
                    "Add the certificate as a row there."
                ).format(
                    frappe.bold(label),
                    frappe.get_desk_link(
                        "Equipment Certificate",
                        other
                    )
                ),
                title=_("Equipment Certificate Exists")
            )

    def set_equipment_details(self):
        previous = self.get_doc_before_save()

        if previous and previous.equipment_register:
            if self.equipment_register != previous.equipment_register:
                frappe.throw(
                    _("Equipment cannot be changed on an existing Equipment Certificate.")
                )

            self.equipment = previous.equipment
            self.vehicle_number = previous.vehicle_number
            return

        if not self.equipment_register:
            if self.is_new():
                frappe.throw(_("Please select Equipment."))
            return

        details = get_equipment_register_details(
            self.equipment_register
        )

        if previous:
            if (
                    previous.equipment != details["equipment"]
                    or (previous.vehicle_number or "") != details["vehicle_number"]
            ):
                frappe.throw(
                    _("The selected equipment does not match the existing certificate.")
                )

        self.equipment = details["equipment"]
        self.equipment_name = details["equipment_name"]
        self.vehicle_number = details["vehicle_number"]

    def validate_expiry_dates1(self):
        previous = self.get_doc_before_save()

        if not previous:
            return

        current_rows = {
            row.name: row
            for row in self.certificates
        }

        for old_row in previous.certificates:
            if not old_row.expiry_date:
                continue

            row = current_rows.get(old_row.name)

            if not row:
                frappe.throw(
                    _(
                        "Certificate {0} cannot be removed. "
                        "Please use the renewal process."
                    ).format(old_row.certificate_type)
                )

            if row.certificate_type != old_row.certificate_type:
                frappe.throw(
                    _("Certificate Type cannot be changed after saving.")
                )

            if (
                    not row.expiry_date
                    or getdate(row.expiry_date) != getdate(old_row.expiry_date)
            ):
                frappe.throw(
                    _(
                        "Row {0}: Expiry Date cannot be changed. "
                        "Please create an Equipment Certificate Renewal."
                    ).format(row.idx)
                )

    def validate_expiry_dates(self):
        previous = self.get_doc_before_save()

        if not previous:
            return

        current_rows = {
            row.name: row
            for row in self.certificates
        }

        renewal = frappe.flags.equipment_certificate_renewal or {}

        renewed_rows = {}

        if renewal.get("certificate") == self.name:
            renewed_rows = renewal.get("rows") or {}

        for old_row in previous.certificates:

            if not old_row.expiry_date:
                continue

            row = current_rows.get(old_row.name)

            if not row:
                frappe.throw(
                    _("Certificate {0} cannot be removed. Please use Renewal.")
                    .format(old_row.certificate_type)
                )

            if row.certificate_type != old_row.certificate_type:
                frappe.throw(
                    _("Row {0}: Certificate Type cannot be changed after saving.")
                    .format(row.idx)
                )

            if (
                    row.expiry_date
                    and getdate(row.expiry_date) == getdate(old_row.expiry_date)
            ):
                continue

            if (
                    row.expiry_date
                    and renewed_rows.get(row.name)
                    == str(getdate(row.expiry_date))
            ):
                continue

            frappe.throw(
                _(
                    "Row {0}: Expiry Date cannot be changed after saving. "
                    "Please create an Equipment Certificate Renewal."
                ).format(row.idx)
            )


