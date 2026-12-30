# from collections import defaultdict
#
# import frappe
# from frappe import _
# from frappe.model.mapper import get_mapped_doc
# from frappe.utils import cint, flt
#
#
# ROW_FIELD = "custom_blanket_order_item"
# EPS = 1e-8
#
#
# def matching_rows(row, bo_rows):
#     matches = [
#         b for b in bo_rows
#         if b.get("parent") == row.get("blanket_order")
#         and b.get("item_code") == row.get("item_code")
#     ]
#
#     ref = row.get(ROW_FIELD)
#
#     if ref:
#         return [
#             b for b in matches
#             if b.get("name") == ref
#         ]
#
#     reg = row.get("custom_reg_no")
#
#     if reg:
#         if len(matches) == 1 and not matches[0].get("custom_reg_no"):
#             return matches
#
#         matches = [
#             b for b in matches
#             if b.get("custom_reg_no") == reg
#         ]
#
#     return matches
#
#
# def resolve_row(row, bo_rows):
#     matches = matching_rows(row, bo_rows)
#
#     if len(matches) != 1:
#         frappe.throw(
#             _(
#                 "PO row {0} ({1}): cannot identify a unique "
#                 "source item in Blanket Order {2}. "
#                 "Create the PO from the Blanket Order or "
#                 "reconcile the historical row."
#             ).format(
#                 row.get("idx") or row.get("name"),
#                 row.get("item_code"),
#                 row.get("blanket_order")
#             ),
#             title=_("Blanket Order Row Required")
#         )
#
#     return matches[0]
#
#
# def get_bo_rows(names, lock=False):
#     names = sorted(set(filter(None, names)))
#
#     if not names:
#         return []
#
#     return frappe.db.sql(
#         """
#         SELECT
#             name,
#             parent,
#             idx,
#             item_code,
#             qty,
#             rate,
#             ordered_qty,
#             custom_ordered_value,
#             custom_reg_no,
#             custom_item_tax_template,
#             custom_cost_center
#         FROM `tabBlanket Order Item`
#         WHERE parent IN %s
#           AND parenttype = 'Blanket Order'
#           AND parentfield = 'items'
#         ORDER BY parent, idx
#         """ + (" FOR UPDATE" if lock else ""),
#         (tuple(names),),
#         as_dict=True
#     )
#
#
# def get_po_rows(
#     names,
#     lock=False,
#     include_drafts=False,
#     exclude_po=None
# ):
#     names = sorted(set(filter(None, names)))
#
#     if not names:
#         return []
#
#     query = """
#         SELECT
#             i.name,
#             i.parent,
#             i.idx,
#             i.item_code,
#             i.blanket_order,
#             i.custom_blanket_order_item,
#             i.custom_reg_no,
#             i.stock_qty,
#             i.net_amount,
#             p.docstatus
#         FROM `tabPurchase Order Item` i
#         INNER JOIN `tabPurchase Order` p
#             ON p.name = i.parent
#         WHERE i.parenttype = 'Purchase Order'
#           AND i.parentfield = 'items'
#           AND i.blanket_order IN %s
#           AND p.docstatus
#     """
#
#     query += " IN (0, 1)" if include_drafts else " = 1"
#
#     args = [tuple(names)]
#
#     if exclude_po:
#         query += " AND p.name != %s"
#         args.append(exclude_po)
#
#     query += " ORDER BY i.blanket_order, i.parent, i.idx"
#
#     if lock:
#         query += " FOR UPDATE"
#
#     return frappe.db.sql(
#         query,
#         tuple(args),
#         as_dict=True
#     )
#
#
# def totals_for_rows(bo_rows, po_rows):
#     totals = defaultdict(
#         lambda: frappe._dict(
#             qty=0.0,
#             value=0.0
#         )
#     )
#
#     unresolved = []
#     by_name = defaultdict(list)
#
#     for b in bo_rows:
#         by_name[b.parent].append(b)
#
#     for row in po_rows:
#         matches = matching_rows(
#             row,
#             by_name[row.blanket_order]
#         )
#
#         if len(matches) != 1:
#             unresolved.append(row)
#             continue
#
#         if cint(row.docstatus) == 1:
#             total = totals[matches[0].name]
#             total.qty += flt(row.stock_qty)
#             total.value += flt(row.net_amount)
#
#     return totals, unresolved
#
#
# def require_resolved(unresolved):
#     if not unresolved:
#         return
#
#     labels = ", ".join(
#         f"{r.parent} / row {r.idx} ({r.name})"
#         for r in unresolved[:10]
#     )
#
#     frappe.throw(
#         _(
#             "Blanket Order has historical PO rows "
#             "with unresolved source allocations: {0}. "
#             "Reconcile them before creating or changing purchases."
#         ).format(labels),
#         title=_("Blanket Order Reconciliation Required")
#     )
#
#
# def lock_orders(names):
#     result = {}
#
#     for name in sorted(set(filter(None, names))):
#         rows = frappe.db.sql(
#             """
#             SELECT
#                 name,
#                 docstatus,
#                 blanket_order_type,
#                 supplier,
#                 company,
#                 custom_is_superseded,
#                 custom_vendor_contract
#             FROM `tabBlanket Order`
#             WHERE name = %s
#             FOR UPDATE
#             """,
#             (name,),
#             as_dict=True
#         )
#
#         if not rows:
#             frappe.throw(
#                 _("Blanket Order {0} not found.").format(name)
#             )
#
#         result[name] = rows[0]
#
#     return result
#
#
# def document_names(doc, previous=None):
#     return {
#         r.get("blanket_order")
#         for parent in (doc, previous)
#         if parent
#         for r in parent.get("items") or []
#         if r.get("blanket_order")
#     }
#
#
# def validate_purchase_order_rows(
#     doc,
#     method=None,
#     previous=None
# ):
#     if previous is None:
#         previous = doc.get_doc_before_save()
#
#     historical = (
#         previous
#         if previous and previous.docstatus == 1
#         else None
#     )
#
#     old_by_name = {
#         r.name: r
#         for r in historical.get("items") or []
#     } if historical else {}
#
#     rows = doc.get("items") or []
#     names = document_names(doc, historical)
#
#     for row in rows:
#         if not row.get("blanket_order") and (
#             row.get(ROW_FIELD)
#             or cint(row.get("against_blanket_order"))
#         ):
#             frappe.throw(
#                 _("Row {0}: Blanket Order reference is missing.").format(
#                     row.idx
#                 )
#             )
#
#         old = old_by_name.get(row.name)
#
#         if old and old.get("blanket_order"):
#             if (
#                 old.blanket_order != row.get("blanket_order")
#                 or old.item_code != row.item_code
#             ):
#                 frappe.throw(
#                     _(
#                         "Row {0}: Cannot change the Blanket Order "
#                         "source of a submitted PO item."
#                     ).format(row.idx)
#                 )
#
#             if (
#                 old.get(ROW_FIELD)
#                 and old.get(ROW_FIELD) != row.get(ROW_FIELD)
#             ):
#                 frappe.throw(
#                     _(
#                         "Row {0}: Cannot change the source "
#                         "Blanket Order child row."
#                     ).format(row.idx)
#                 )
#
#     if not names:
#         return
#
#     from oerp_custom.doctype_functions.contract_variation_integration import (
#         lock_po_roots
#     )
#
#     lock_po_roots(doc, historical)
#
#     orders = lock_orders(names)
#     bo_rows = get_bo_rows(names, lock=True)
#
#     by_name = {
#         b.name: b
#         for b in bo_rows
#     }
#
#     requested = defaultdict(float)
#
#     totals, unresolved = totals_for_rows(
#         bo_rows,
#         get_po_rows(
#             names,
#             lock=True,
#             exclude_po=doc.name
#         )
#     )
#
#     require_resolved(unresolved)
#
#     for row in rows:
#         if not row.get("blanket_order"):
#             continue
#
#         order = orders[row.blanket_order]
#         source = resolve_row(row, bo_rows)
#         old = old_by_name.get(row.name)
#
#         if cint(order.custom_is_superseded):
#             if not old:
#                 frappe.throw(
#                     _("Blanket Order {0} is superseded.").format(
#                         order.name
#                     )
#                 )
#
#         if (
#             order.docstatus != 1
#             or order.blanket_order_type != "Purchasing"
#         ):
#             frappe.throw(
#                 _("Use a submitted Purchasing Blanket Order.")
#             )
#
#         if (
#             doc.company,
#             doc.supplier
#         ) != (
#             order.company,
#             order.supplier
#         ):
#             frappe.throw(
#                 _(
#                     "Row {0}: Supplier and Company must "
#                     "match its Blanket Order."
#                 ).format(row.idx)
#             )
#
#         if (
#             source.get("custom_reg_no")
#             and row.get("custom_reg_no")
#             and row.custom_reg_no != source.custom_reg_no
#         ):
#             frappe.throw(
#                 _(
#                     "Row {0}: Registration number does not "
#                     "match the source BO row."
#                 ).format(row.idx)
#             )
#
#         row.set(ROW_FIELD, source.name)
#         row.set("against_blanket_order", 1)
#
#         if (
#             row.get("uom") != row.get("stock_uom")
#             or abs(flt(row.get("conversion_factor")) - 1) > EPS
#         ):
#             frappe.throw(
#                 _(
#                     "Row {0}: Blanket Order items must use "
#                     "the stock UOM."
#                 ).format(row.idx)
#             )
#
#         qty = flt(row.qty)
#
#         if qty <= 0:
#             frappe.throw(
#                 _("Row {0}: Blanket Order quantity must be positive.").format(
#                     row.idx
#                 )
#             )
#
#         if abs(flt(row.stock_qty) - qty) > EPS:
#             frappe.throw(
#                 _(
#                     "Row {0}: Stock quantity must equal "
#                     "the ordered quantity."
#                 ).format(row.idx)
#             )
#
#         precision = row.precision("rate")
#
#         if (
#             flt(row.rate, precision)
#             != flt(source.rate, precision)
#             or flt(row.blanket_order_rate, precision)
#             != flt(source.rate, precision)
#         ):
#             frappe.throw(
#                 _("Row {0}: Rate must match Blanket Order row {1}.").format(
#                     row.idx,
#                     source.idx
#                 )
#             )
#
#         requested[source.name] += qty
#
#     for source_id, qty in requested.items():
#         source = by_name[source_id]
#
#         remaining = max(
#             0.0,
#             flt(source.qty) - totals[source_id].qty
#         )
#
#         if qty - remaining > EPS:
#             frappe.throw(
#                 _(
#                     "Blanket Order {0}, row {1} ({2}): "
#                     "only {3} quantity remains; requested {4}."
#                 ).format(
#                     source.parent,
#                     source.idx,
#                     source.item_code,
#                     remaining,
#                     qty
#                 ),
#                 title=_("Blanket Order Quantity Exceeded")
#             )
#
#
# def balances(name, lock=False):
#     bo_rows = get_bo_rows(
#         [name],
#         lock=lock
#     )
#
#     totals, unresolved = totals_for_rows(
#         bo_rows,
#         get_po_rows([name], lock=lock)
#     )
#
#     require_resolved(unresolved)
#
#     for b in bo_rows:
#         b.ordered_qty = totals[b.name].qty
#
#         b.custom_ordered_value = totals[b.name].value
#
#         b.remaining_qty = max(
#             0.0,
#             flt(b.qty) - b.ordered_qty
#         )
#
#     return bo_rows
#
#
# def sync_balances(names):
#     names = sorted(set(filter(None, names)))
#
#     if not names:
#         return
#
#     orders = lock_orders(names)
#
#     for name, order in orders.items():
#         if order.blanket_order_type != "Purchasing":
#             continue
#
#         bo_rows = get_bo_rows(
#             [name],
#             lock=True
#         )
#
#         totals, unresolved = totals_for_rows(
#             bo_rows,
#             get_po_rows([name], lock=True)
#         )
#
#         require_resolved(unresolved)
#
#         for b in bo_rows:
#             total = totals[b.name]
#
#             if (
#                 abs(flt(b.ordered_qty) - total.qty) > EPS
#                 or abs(flt(b.custom_ordered_value) - total.value) > EPS
#             ):
#                 frappe.db.set_value(
#                     "Blanket Order Item",
#                     b.name,
#                     {
#                         "ordered_qty": total.qty,
#                         "custom_ordered_value": total.value
#                     },
#                     update_modified=False
#                 )
#
#
# def map_purchase_order(source_name):
#     from erpnext.stock.doctype.item.item import (
#         get_item_defaults
#     )
#
#     bo = frappe.get_doc(
#         "Blanket Order",
#         source_name
#     )
#
#     bo.check_permission("read")
#
#     if (
#         bo.docstatus != 1
#         or bo.blanket_order_type != "Purchasing"
#         or bo.get("custom_is_superseded")
#     ):
#         frappe.throw(
#             _(
#                 "Use a submitted, non-superseded "
#                 "Purchasing Blanket Order."
#             )
#         )
#
#     remaining = {
#         b.name: b.remaining_qty
#         for b in balances(source_name)
#     }
#
#     def map_item(source, target, source_parent):
#         target.set(ROW_FIELD, source.name)
#
#         target.blanket_order = source_name
#         target.against_blanket_order = 1
#
#         target.qty = remaining[source.name]
#         target.rate = source.rate
#         target.price_list_rate = source.rate
#         target.blanket_order_rate = source.rate
#
#         target.custom_reg_no = source.get("custom_reg_no")
#
#         item = get_item_defaults(
#             source.item_code,
#             source_parent.company
#         )
#
#         if item:
#             target.item_name = item.get("item_name")
#             target.description = item.get("description")
#             target.uom = item.get("stock_uom")
#
#     target = get_mapped_doc(
#         "Blanket Order",
#         source_name,
#         {
#             "Blanket Order": {
#                 "doctype": "Purchase Order",
#                 "validation": {
#                     "docstatus": ["=", 1]
#                 },
#                 "field_no_map": [
#                     "naming_series",
#                     "amended_from"
#                 ]
#             },
#             "Blanket Order Item": {
#                 "doctype": "Purchase Order Item",
#                 "field_map": {
#                     "name": ROW_FIELD,
#                     "rate": "blanket_order_rate",
#                     "parent": "blanket_order"
#                 },
#                 "condition": lambda row: (
#                     remaining.get(row.name, 0) > EPS
#                 ),
#                 "postprocess": map_item
#             }
#         }
#     )
#
#     if not target.items:
#         frappe.throw(
#             _(
#                 "There are no remaining quantities on "
#                 "the selected Blanket Order rows."
#             )
#         )
#
#     target.group_same_items = 0
#     target.ignore_pricing_rule = 1
#
#     target.set_missing_values()
#
#     return target
#
#
# def install_po_validator():
#     from erpnext.buying.doctype.purchase_order import (
#         purchase_order as core
#     )
#
#     original = core.validate_against_blanket_order
#
#     if getattr(original, "_oerp_row_dispatch", False):
#         return
#
#     def dispatch(doc):
#         validator = getattr(
#             doc,
#             "_validate_oerp_blanket_order_rows",
#             None
#         )
#
#         if validator is not None:
#             return validator()
#
#         return original(doc)
#
#     dispatch._oerp_row_dispatch = True
#
#     core.validate_against_blanket_order = dispatch
#
#
# def reconcile_blanket_order(
#     name,
#     assignments=None,
#     apply=False
# ):
#     apply = cint(apply)
#     assignments = assignments or {}
#
#     bo = frappe.get_doc("Blanket Order", name)
#
#     if (
#         bo.blanket_order_type != "Purchasing"
#         or bo.docstatus != 1
#     ):
#         frappe.throw(
#             _("Use a submitted Purchasing Blanket Order.")
#         )
#
#     if apply:
#         from oerp_custom.doctype_functions.contract_variation_integration import (
#             lock_root
#         )
#
#         from oerp_custom.doctype_functions.contract_variation import (
#             root_for_contract
#         )
#
#         lock_root(
#             root_for_contract(
#                 bo.get("custom_vendor_contract")
#             )
#         )
#
#         lock_orders([name])
#
#     bo_rows = get_bo_rows(
#         [name],
#         lock=apply
#     )
#
#     po_rows = get_po_rows(
#         [name],
#         lock=apply,
#         include_drafts=True
#     )
#
#     by_po = {
#         p.name: p
#         for p in po_rows
#     }
#
#     if set(assignments) - set(by_po):
#         frappe.throw(
#             _(
#                 "An assignment refers to a PO row not "
#                 "belonging to this Blanket Order."
#             )
#         )
#
#     linked = []
#
#     for p in po_rows:
#         previous = p.get(ROW_FIELD)
#
#         if p.name in assignments:
#             chosen = assignments[p.name]
#
#             if not chosen:
#                 frappe.throw(
#                     _(
#                         "An explicit Blanket Order child "
#                         "row is required for {0}."
#                     ).format(p.name)
#                 )
#
#             if (
#                 previous
#                 and previous != chosen
#                 and matching_rows(p, bo_rows)
#             ):
#                 frappe.throw(
#                     _(
#                         "PO row {0} already has a valid "
#                         "source reference; do not change its history."
#                     ).format(p.name)
#                 )
#
#             p[ROW_FIELD] = chosen
#
#         matches = matching_rows(p, bo_rows)
#
#         if p.name in assignments:
#             if (
#                 len(matches) != 1
#                 or (
#                     p.custom_reg_no
#                     and matches[0].custom_reg_no
#                     and p.custom_reg_no != matches[0].custom_reg_no
#                 )
#             ):
#                 frappe.throw(
#                     _("Invalid explicit source assignment for PO row {0}.").format(
#                         p.name
#                     )
#                 )
#
#         if (
#             len(matches) == 1
#             and previous != matches[0].name
#         ):
#             p[ROW_FIELD] = matches[0].name
#
#             linked.append({
#                 "po": p.parent,
#                 "po_item": p.name,
#                 "bo_item": matches[0].name
#             })
#
#     totals, unresolved = totals_for_rows(
#         bo_rows,
#         po_rows
#     )
#
#     blocked = [
#         p for p in unresolved
#         if cint(p.docstatus) == 1
#     ]
#
#     result = {
#         "blanket_order": name,
#         "links_to_backfill": linked,
#         "unresolved": [
#             {
#                 "po": p.parent,
#                 "po_item": p.name,
#                 "idx": p.idx,
#                 "item_code": p.item_code,
#                 "registration": p.custom_reg_no,
#                 "docstatus": p.docstatus,
#                 "candidates": [
#                     b.name for b in bo_rows
#                     if b.item_code == p.item_code
#                 ]
#             }
#             for p in unresolved
#         ],
#         "balances": [
#             {
#                 "bo_item": b.name,
#                 "idx": b.idx,
#                 "item_code": b.item_code,
#                 "registration": b.custom_reg_no,
#                 "qty": flt(b.qty),
#                 "ordered_qty": totals[b.name].qty,
#                 "ordered_value": totals[b.name].value,
#                 "remaining": max(
#                     0.0,
#                     flt(b.qty) - totals[b.name].qty
#                 )
#             }
#             for b in bo_rows
#         ] if not blocked else [],
#         "blocked": bool(blocked)
#     }
#
#     if apply:
#         for link in linked:
#             frappe.db.set_value(
#                 "Purchase Order Item",
#                 link["po_item"],
#                 ROW_FIELD,
#                 link["bo_item"],
#                 update_modified=False
#             )
#
#         if not blocked:
#             sync_balances([name])
#
#     return result
#
#
# def backfill_existing_orders():
#     names = frappe.get_all(
#         "Blanket Order",
#         filters={
#             "blanket_order_type": "Purchasing",
#             "docstatus": 1
#         },
#         pluck="name",
#         order_by="name"
#     )
#
#     unresolved = []
#
#     for name in names:
#         result = reconcile_blanket_order(
#             name,
#             apply=True
#         )
#
#         unresolved.extend(
#             result["unresolved"]
#         )
#
#     print(
#         f"Blanket Order row tracking: "
#         f"checked {len(names)} orders; "
#         f"{len(unresolved)} legacy PO rows need review."
#     )
#
#     for row in unresolved:
#         print(row)


from collections import defaultdict

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import cint, flt


ROW_FIELD = "custom_blanket_order_item"
EPS = 1e-8


def matching_rows(row, bo_rows):
    matches = [
        b for b in bo_rows
        if b.get("parent") == row.get("blanket_order")
        and b.get("item_code") == row.get("item_code")
    ]

    ref = row.get(ROW_FIELD)

    if ref:
        return [
            b for b in matches
            if b.get("name") == ref
        ]

    reg = row.get("custom_reg_no")

    if reg:
        if len(matches) == 1 and not matches[0].get("custom_reg_no"):
            return matches

        matches = [
            b for b in matches
            if b.get("custom_reg_no") == reg
        ]

    return matches


def resolve_row(row, bo_rows):
    matches = matching_rows(row, bo_rows)

    if len(matches) != 1:
        frappe.throw(
            _(
                "PO row {0} ({1}): cannot identify a unique "
                "source item in Blanket Order {2}. "
                "Create the PO from the Blanket Order or "
                "reconcile the historical row."
            ).format(
                row.get("idx") or row.get("name"),
                row.get("item_code"),
                row.get("blanket_order")
            ),
            title=_("Blanket Order Row Required")
        )

    return matches[0]


def get_bo_rows(names, lock=False):
    names = sorted(set(filter(None, names)))

    if not names:
        return []

    return frappe.db.sql(
        """
        SELECT
            name,
            parent,
            idx,
            item_code,
            qty,
            rate,
            ordered_qty,
            custom_ordered_value,
            custom_reg_no,
            custom_item_tax_template,
            custom_cost_center
        FROM `tabBlanket Order Item`
        WHERE parent IN %s
          AND parenttype = 'Blanket Order'
          AND parentfield = 'items'
        ORDER BY parent, idx
        """ + (" FOR UPDATE" if lock else ""),
        (tuple(names),),
        as_dict=True
    )


def get_po_rows(
    names,
    lock=False,
    include_drafts=False,
    exclude_po=None
):
    names = sorted(set(filter(None, names)))

    if not names:
        return []

    query = """
        SELECT
            i.name,
            i.parent,
            i.idx,
            i.item_code,
            i.blanket_order,
            i.custom_blanket_order_item,
            i.custom_reg_no,
            i.stock_qty,
            i.net_amount,
            p.docstatus
        FROM `tabPurchase Order Item` i
        INNER JOIN `tabPurchase Order` p
            ON p.name = i.parent
        WHERE i.parenttype = 'Purchase Order'
          AND i.parentfield = 'items'
          AND i.blanket_order IN %s
          AND p.docstatus
    """

    query += " IN (0, 1)" if include_drafts else " = 1"

    args = [tuple(names)]

    if exclude_po:
        query += " AND p.name != %s"
        args.append(exclude_po)

    query += " ORDER BY i.blanket_order, i.parent, i.idx"

    if lock:
        query += " FOR UPDATE"

    return frappe.db.sql(
        query,
        tuple(args),
        as_dict=True
    )


def totals_for_rows(bo_rows, po_rows):
    totals = defaultdict(
        lambda: frappe._dict(
            qty=0.0,
            value=0.0
        )
    )

    unresolved = []
    by_name = defaultdict(list)

    for b in bo_rows:
        by_name[b.parent].append(b)

    for row in po_rows:
        matches = matching_rows(
            row,
            by_name[row.blanket_order]
        )

        if len(matches) != 1:
            unresolved.append(row)
            continue

        if cint(row.docstatus) == 1:
            total = totals[matches[0].name]
            total.qty += flt(row.stock_qty)
            total.value += flt(row.net_amount)

    return totals, unresolved


def require_resolved(unresolved):
    if not unresolved:
        return

    labels = ", ".join(
        f"{r.parent} / row {r.idx} ({r.name})"
        for r in unresolved[:10]
    )

    frappe.throw(
        _(
            "Blanket Order has historical PO rows "
            "with unresolved source allocations: {0}. "
            "Reconcile them before creating or changing purchases."
        ).format(labels),
        title=_("Blanket Order Reconciliation Required")
    )


def lock_orders(names):
    result = {}

    for name in sorted(set(filter(None, names))):
        rows = frappe.db.sql(
            """
            SELECT
                name,
                docstatus,
                blanket_order_type,
                supplier,
                company,
                custom_is_superseded,
                custom_vendor_contract
            FROM `tabBlanket Order`
            WHERE name = %s
            FOR UPDATE
            """,
            (name,),
            as_dict=True
        )

        if not rows:
            frappe.throw(
                _("Blanket Order {0} not found.").format(name)
            )

        result[name] = rows[0]

    return result


def document_names(doc, previous=None):
    return {
        r.get("blanket_order")
        for parent in (doc, previous)
        if parent
        for r in parent.get("items") or []
        if r.get("blanket_order")
    }


def validate_purchase_order_rows(
    doc,
    method=None,
    previous=None
):
    if previous is None:
        previous = doc.get_doc_before_save()

    historical = (
        previous
        if previous and previous.docstatus == 1
        else None
    )

    old_by_name = {
        r.name: r
        for r in historical.get("items") or []
    } if historical else {}

    rows = doc.get("items") or []
    names = document_names(doc, historical)

    for row in rows:
        if not row.get("blanket_order") and (
            row.get(ROW_FIELD)
            or cint(row.get("against_blanket_order"))
        ):
            frappe.throw(
                _("Row {0}: Blanket Order reference is missing.").format(
                    row.idx
                )
            )

        old = old_by_name.get(row.name)

        if old and old.get("blanket_order"):
            if (
                old.blanket_order != row.get("blanket_order")
                or old.item_code != row.item_code
            ):
                frappe.throw(
                    _(
                        "Row {0}: Cannot change the Blanket Order "
                        "source of a submitted PO item."
                    ).format(row.idx)
                )

            if (
                old.get(ROW_FIELD)
                and old.get(ROW_FIELD) != row.get(ROW_FIELD)
            ):
                frappe.throw(
                    _(
                        "Row {0}: Cannot change the source "
                        "Blanket Order child row."
                    ).format(row.idx)
                )

    if not names:
        return

    from oerp_custom.doctype_functions.contract_variation_integration import (
        lock_po_roots
    )

    lock_po_roots(doc, historical)

    orders = lock_orders(names)
    bo_rows = get_bo_rows(names, lock=True)

    by_name = {
        b.name: b
        for b in bo_rows
    }

    requested = defaultdict(float)

    totals, unresolved = totals_for_rows(
        bo_rows,
        get_po_rows(
            names,
            lock=True,
            exclude_po=doc.name
        )
    )

    require_resolved(unresolved)

    for row in rows:
        if not row.get("blanket_order"):
            continue

        order = orders[row.blanket_order]
        source = resolve_row(row, bo_rows)
        old = old_by_name.get(row.name)

        if cint(order.custom_is_superseded):
            if not old:
                frappe.throw(
                    _("Blanket Order {0} is superseded.").format(
                        order.name
                    )
                )

        if (
            order.docstatus != 1
            or order.blanket_order_type != "Purchasing"
        ):
            frappe.throw(
                _("Use a submitted Purchasing Blanket Order.")
            )

        if (
            doc.company,
            doc.supplier
        ) != (
            order.company,
            order.supplier
        ):
            frappe.throw(
                _(
                    "Row {0}: Supplier and Company must "
                    "match its Blanket Order."
                ).format(row.idx)
            )

        if (
            source.get("custom_reg_no")
            and row.get("custom_reg_no")
            and row.custom_reg_no != source.custom_reg_no
        ):
            frappe.throw(
                _(
                    "Row {0}: Registration number does not "
                    "match the source BO row."
                ).format(row.idx)
            )

        row.set(ROW_FIELD, source.name)
        row.set("against_blanket_order", 1)

        if (
            row.get("uom") != row.get("stock_uom")
            or abs(flt(row.get("conversion_factor")) - 1) > EPS
        ):
            frappe.throw(
                _(
                    "Row {0}: Blanket Order items must use "
                    "the stock UOM."
                ).format(row.idx)
            )

        qty = flt(row.qty)

        if qty <= 0:
            frappe.throw(
                _("Row {0}: Blanket Order quantity must be positive.").format(
                    row.idx
                )
            )

        if abs(flt(row.stock_qty) - qty) > EPS:
            frappe.throw(
                _(
                    "Row {0}: Stock quantity must equal "
                    "the ordered quantity."
                ).format(row.idx)
            )

        precision = row.precision("rate")

        if (
            flt(row.rate, precision)
            != flt(source.rate, precision)
            or flt(row.blanket_order_rate, precision)
            != flt(source.rate, precision)
        ):
            frappe.throw(
                _("Row {0}: Rate must match Blanket Order row {1}.").format(
                    row.idx,
                    source.idx
                )
            )

        requested[source.name] += qty

    for source_id, qty in requested.items():
        source = by_name[source_id]

        remaining = max(
            0.0,
            flt(source.qty) - totals[source_id].qty
        )

        if qty - remaining > EPS:
            frappe.throw(
                _(
                    "Blanket Order {0}, row {1} ({2}): "
                    "only {3} quantity remains; requested {4}."
                ).format(
                    source.parent,
                    source.idx,
                    source.item_code,
                    remaining,
                    qty
                ),
                title=_("Blanket Order Quantity Exceeded")
            )


def balances(name, lock=False):
    bo_rows = get_bo_rows(
        [name],
        lock=lock
    )

    totals, unresolved = totals_for_rows(
        bo_rows,
        get_po_rows([name], lock=lock)
    )

    require_resolved(unresolved)

    for b in bo_rows:
        b.ordered_qty = totals[b.name].qty

        b.custom_ordered_value = totals[b.name].value

        b.remaining_qty = max(
            0.0,
            flt(b.qty) - b.ordered_qty
        )

    return bo_rows


def sync_balances(names):
    names = sorted(set(filter(None, names)))

    if not names:
        return

    orders = lock_orders(names)

    for name, order in orders.items():
        if order.blanket_order_type != "Purchasing":
            continue

        bo_rows = get_bo_rows(
            [name],
            lock=True
        )

        totals, unresolved = totals_for_rows(
            bo_rows,
            get_po_rows([name], lock=True)
        )

        require_resolved(unresolved)

        for b in bo_rows:
            total = totals[b.name]

            if (
                abs(flt(b.ordered_qty) - total.qty) > EPS
                or abs(flt(b.custom_ordered_value) - total.value) > EPS
            ):
                frappe.db.set_value(
                    "Blanket Order Item",
                    b.name,
                    {
                        "ordered_qty": total.qty,
                        "custom_ordered_value": total.value
                    },
                    update_modified=False
                )


def map_purchase_order(source_name):
    from erpnext.stock.doctype.item.item import (
        get_item_defaults
    )

    bo = frappe.get_doc(
        "Blanket Order",
        source_name
    )

    bo.check_permission("read")

    if (
        bo.docstatus != 1
        or bo.blanket_order_type != "Purchasing"
        or bo.get("custom_is_superseded")
    ):
        frappe.throw(
            _(
                "Use a submitted, non-superseded "
                "Purchasing Blanket Order."
            )
        )

    remaining = {
        b.name: b.remaining_qty
        for b in balances(source_name)
    }

    from oerp_custom.doctype_functions.vendor_sq_comparison import copy_po_row

    def map_item(source, target, source_parent):
        copy_po_row(source, target, source_parent)
        target.set(ROW_FIELD, source.name)

        target.blanket_order = source_name
        target.against_blanket_order = 1

        target.qty = remaining[source.name]
        target.rate = source.rate
        target.price_list_rate = source.rate
        target.blanket_order_rate = source.rate

        target.custom_reg_no = source.get("custom_reg_no")

        item = get_item_defaults(
            source.item_code,
            source_parent.company
        )

        if item:
            target.item_name = item.get("item_name")
            target.description = item.get("description")
            target.uom = item.get("stock_uom")

    target = get_mapped_doc(
        "Blanket Order",
        source_name,
        {
            "Blanket Order": {
                "doctype": "Purchase Order",
                "validation": {
                    "docstatus": ["=", 1]
                },
                "field_no_map": [
                    "naming_series",
                    "amended_from"
                ]
            },
            "Blanket Order Item": {
                "doctype": "Purchase Order Item",
                "field_map": {
                    "name": ROW_FIELD,
                    "rate": "blanket_order_rate",
                    "parent": "blanket_order"
                },
                "condition": lambda row: (
                    remaining.get(row.name, 0) > EPS
                ),
                "postprocess": map_item
            }
        }
    )

    if not target.items:
        frappe.throw(
            _(
                "There are no remaining quantities on "
                "the selected Blanket Order rows."
            )
        )

    target.group_same_items = 0
    target.ignore_pricing_rule = 1

    if bo.get("custom_supplier_quotation") and bo.get("custom_contract_currency"):
        target.currency = bo.custom_contract_currency
    target.set_missing_values()

    return target


def install_po_validator():
    from erpnext.buying.doctype.purchase_order import (
        purchase_order as core
    )

    original = core.validate_against_blanket_order

    if getattr(original, "_oerp_row_dispatch", False):
        return

    def dispatch(doc):
        validator = getattr(
            doc,
            "_validate_oerp_blanket_order_rows",
            None
        )

        if validator is not None:
            return validator()

        return original(doc)

    dispatch._oerp_row_dispatch = True

    core.validate_against_blanket_order = dispatch


def reconcile_blanket_order(
    name,
    assignments=None,
    apply=False
):
    apply = cint(apply)
    assignments = assignments or {}

    bo = frappe.get_doc("Blanket Order", name)

    if (
        bo.blanket_order_type != "Purchasing"
        or bo.docstatus != 1
    ):
        frappe.throw(
            _("Use a submitted Purchasing Blanket Order.")
        )

    if apply:
        from oerp_custom.doctype_functions.contract_variation_integration import (
            lock_root
        )

        from oerp_custom.doctype_functions.contract_variation import (
            root_for_contract
        )

        lock_root(
            root_for_contract(
                bo.get("custom_vendor_contract")
            )
        )

        lock_orders([name])

    bo_rows = get_bo_rows(
        [name],
        lock=apply
    )

    po_rows = get_po_rows(
        [name],
        lock=apply,
        include_drafts=True
    )

    by_po = {
        p.name: p
        for p in po_rows
    }

    if set(assignments) - set(by_po):
        frappe.throw(
            _(
                "An assignment refers to a PO row not "
                "belonging to this Blanket Order."
            )
        )

    linked = []

    for p in po_rows:
        previous = p.get(ROW_FIELD)

        if p.name in assignments:
            chosen = assignments[p.name]

            if not chosen:
                frappe.throw(
                    _(
                        "An explicit Blanket Order child "
                        "row is required for {0}."
                    ).format(p.name)
                )

            if (
                previous
                and previous != chosen
                and matching_rows(p, bo_rows)
            ):
                frappe.throw(
                    _(
                        "PO row {0} already has a valid "
                        "source reference; do not change its history."
                    ).format(p.name)
                )

            p[ROW_FIELD] = chosen

        matches = matching_rows(p, bo_rows)

        if p.name in assignments:
            if (
                len(matches) != 1
                or (
                    p.custom_reg_no
                    and matches[0].custom_reg_no
                    and p.custom_reg_no != matches[0].custom_reg_no
                )
            ):
                frappe.throw(
                    _("Invalid explicit source assignment for PO row {0}.").format(
                        p.name
                    )
                )

        if (
            len(matches) == 1
            and previous != matches[0].name
        ):
            p[ROW_FIELD] = matches[0].name

            linked.append({
                "po": p.parent,
                "po_item": p.name,
                "bo_item": matches[0].name
            })

    totals, unresolved = totals_for_rows(
        bo_rows,
        po_rows
    )

    blocked = [
        p for p in unresolved
        if cint(p.docstatus) == 1
    ]

    result = {
        "blanket_order": name,
        "links_to_backfill": linked,
        "unresolved": [
            {
                "po": p.parent,
                "po_item": p.name,
                "idx": p.idx,
                "item_code": p.item_code,
                "registration": p.custom_reg_no,
                "docstatus": p.docstatus,
                "candidates": [
                    b.name for b in bo_rows
                    if b.item_code == p.item_code
                ]
            }
            for p in unresolved
        ],
        "balances": [
            {
                "bo_item": b.name,
                "idx": b.idx,
                "item_code": b.item_code,
                "registration": b.custom_reg_no,
                "qty": flt(b.qty),
                "ordered_qty": totals[b.name].qty,
                "ordered_value": totals[b.name].value,
                "remaining": max(
                    0.0,
                    flt(b.qty) - totals[b.name].qty
                )
            }
            for b in bo_rows
        ] if not blocked else [],
        "blocked": bool(blocked)
    }

    if apply:
        for link in linked:
            frappe.db.set_value(
                "Purchase Order Item",
                link["po_item"],
                ROW_FIELD,
                link["bo_item"],
                update_modified=False
            )

        if not blocked:
            sync_balances([name])

    return result


def backfill_existing_orders():
    names = frappe.get_all(
        "Blanket Order",
        filters={
            "blanket_order_type": "Purchasing",
            "docstatus": 1
        },
        pluck="name",
        order_by="name"
    )

    unresolved = []

    for name in names:
        result = reconcile_blanket_order(
            name,
            apply=True
        )

        unresolved.extend(
            result["unresolved"]
        )

    print(
        f"Blanket Order row tracking: "
        f"checked {len(names)} orders; "
        f"{len(unresolved)} legacy PO rows need review."
    )

    for row in unresolved:
        print(row)