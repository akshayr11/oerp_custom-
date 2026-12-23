# import frappe
# from frappe import _
# from frappe.model.document import Document
# from frappe.model.naming import validate_name
#
#
# class CompanyNamingMixin(Document):
#
#     def set_new_name(
#         self,
#         force=False,
#         set_name=None,
#         set_child_names=True
#     ):
#         super().set_new_name(
#             force=force,
#             set_name=set_name,
#             set_child_names=set_child_names
#         )
#
#         if not self.is_new():
#             return
#
#         if self.get("amended_from") or set_name:
#             return
#
#         company = self.get("company")
#
#         if not company or not self.name:
#             return
#
#         abbr = frappe.get_cached_value(
#             "Company",
#             company,
#             "abbr"
#         )
#
#         if not abbr:
#             frappe.throw(
#                 _("Company {0} does not have an abbreviation.").format(
#                     company
#                 )
#             )
#
#         prefix = f"{abbr.strip()}-"
#
#         if not self.name.startswith(prefix):
#             self.name = validate_name(
#                 self.doctype,
#                 f"{prefix}{self.name}"
#             )
#
#             self.set_parent_in_children()

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import validate_name


class CompanyNamingMixin(Document):

    def set_new_name(
        self,
        force=False,
        set_name=None,
        set_child_names=True
    ):
        super().set_new_name(
            force=force,
            set_name=set_name,
            set_child_names=set_child_names
        )

        if not self.is_new():
            return

        if self.get("amended_from") or set_name:
            return

        company = self.get("company")

        if not company or not self.name:
            return

        abbr = (
            frappe.get_cached_value(
                "Company",
                company,
                "abbr"
            ) or ""
        ).strip()

        if not abbr:
            frappe.throw(
                _("Company {0} does not have an abbreviation.").format(
                    company
                )
            )

        prefix = f"{abbr}-"

        if self.name.startswith(prefix):
            original_name = self.name[len(prefix):]
        else:
            original_name = self.name

        final_name = f"{prefix}{original_name.lstrip('-')}"

        if self.name != final_name:
            self.name = validate_name(
                self.doctype,
                final_name
            )

            self.set_parent_in_children()