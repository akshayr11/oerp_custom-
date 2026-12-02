import frappe
from frappe import _
from frappe.model.naming import make_autoname


def validate_client_po_cost_center(doc, method=None):
    """A chosen Client PO must belong to this Stock Entry's own Cost Center.

    The client only filters the Client PO dropdown to make this pleasant
    (public/js/stock_entry.js); this is what actually enforces it for
    API/import-created Stock Entries -- same convention as
    oerp_custom.overrides.item.validate_item_category.
    """
    if not doc.get("custom_client_po"):
        return

    po_cost_center = frappe.db.get_value("Client PO", doc.custom_client_po, "cost_center")
    if po_cost_center and po_cost_center != doc.cost_center:
        frappe.throw(
            _("Client PO {0} belongs to Cost Center {1}, not {2}.").format(
                frappe.bold(doc.custom_client_po), frappe.bold(po_cost_center), frappe.bold(doc.cost_center)
            ),
            title=_("Client PO / Cost Center Mismatch"),
        )


def create_tool_registry_records(doc, method):
    """Runs on Stock Entry submit.
    Creates one Tool Registry per unit for items in the 'Tools' item group.
    """
    for row in doc.items:
        item_group = row.get("item_group") or frappe.db.get_value(
            "Item", row.item_code, "item_group"
        )
        if item_group != "Tool":
            continue

        qty = int(row.qty or 0)
        for _ in range(qty):
            tool_no = make_autoname("TL-.MM.-.YY.-.####")

            tool = frappe.new_doc("Tool Registry")
            tool.tool_no = tool_no
            tool.name = tool_no  # force document name = tool_no
            tool.stock_issue_no = doc.name
            tool.item_code = row.item_code
            tool.crew_name = row.get("custom_crew")
            tool.custodian_employee_no = row.get("custom_employee")
            tool.asset_no = row.get("custom_asset_no")
            tool.tool_status = "Active"
            tool.insert(ignore_permissions=True)

    frappe.db.commit()