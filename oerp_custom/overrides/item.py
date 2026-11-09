import frappe
from frappe import _

DEFAULT_REQUEST_TYPE = "Purchase"


def validate_item_category(doc, method=None):
	"""Item Group is the item's Main Category; Sub Category (fieldname
	item_sub_category) must be a child of that Item Group in the Item Group
	tree — this is what Material Request's "By Service" item filtering
	matches on now (replacing the old separate Service Type doctype).

	The client only filters the Sub Category dropdown to make this
	pleasant (item.js); this is what actually enforces it for
	API/import-created Items.
	"""
	if not doc.item_sub_category:
		return

	parent = frappe.db.get_value("Item Group", doc.item_sub_category, "parent_item_group")
	if parent != doc.item_group:
		frappe.throw(
			_("Sub Category {0} is not under Item Group {1}.").format(
				frappe.bold(doc.item_sub_category), frappe.bold(doc.item_group)
			),
			title=_("Invalid Sub Category"),
		)


def sync_qty_level_to_reorder(doc, method=None):
    for row in doc.get("custom_item_qty_level") or []:
        if not row.store:
            continue

        existing = next(
            (r for r in (doc.get("reorder_levels") or []) if r.warehouse == row.store),
            None,
        )

        values = {
            "warehouse": row.store,
            "warehouse_group": row.store,
            "warehouse_reorder_level": row.minimum or 0,
            "warehouse_reorder_qty": row.maximum or 0,
            "material_request_type": DEFAULT_REQUEST_TYPE,
        }

        if existing:
            existing.update(values)
        else:
            doc.append("reorder_levels", values)