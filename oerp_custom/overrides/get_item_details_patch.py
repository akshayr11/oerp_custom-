import json

import frappe
from erpnext.stock.get_item_details import get_item_details as _get_item_details


@frappe.whitelist()
def get_item_details(*args, **kwargs):
    """Workaround for https://github.com/frappe/erpnext/issues/51345.

    Frappe's automatic argument-type coercion (frappe/utils/typing_validations.py)
    tries to validate the incoming ctx/args value against get_item_details'
    `frappe._dict` type hint using pydantic's validate_python -- which only
    accepts an already-constructed dict, not a JSON string. The client sends
    ctx as a JSON string (frappe.call's normal behavior for complex args), so
    validation throws before the real function body ever runs.

    This wrapper intercepts the call first, manually parses any JSON-string
    argument into a frappe._dict, then calls the real implementation
    directly -- bypassing the layer that raises the error.

    frappe.call() also injects a "cmd" key into kwargs (the dotted method
    path being invoked) that the real function doesn't accept -- normally
    frappe filters this out via its own internal argument matching before
    calling the target, but since this wrapper forwards kwargs generically,
    it has to strip that key itself.
    """
    kwargs.pop("cmd", None)

    for key in ("ctx", "args"):
        if key in kwargs and isinstance(kwargs[key], str):
            kwargs[key] = frappe._dict(json.loads(kwargs[key]))

    out = _get_item_details(*args, **kwargs)
    apply_blanket_order_tax(kwargs.get("ctx") or kwargs.get("args") or (args[0] if args else None), out)
    return out


def apply_blanket_order_tax_old(ctx, out):
    """Purchase Order row from a Blanket Order: the Blanket Order row's tax (none if it has none)
    instead of the Item's default, so the form shows the contract's tax before saving. The server
    re-applies it on save (purchase_order.apply_blanket_order_item_tax)."""
    if not isinstance(ctx, dict) or not out:
        return
    if ctx.get("doctype") != "Purchase Order" or not ctx.get("blanket_order") or not ctx.get("item_code"):
        return
    rows = frappe.get_all(
        "Blanket Order Item",
        filters={"parent": ctx["blanket_order"], "parenttype": "Blanket Order", "item_code": ctx["item_code"]},
        pluck="custom_item_tax_template",
        limit=1,
    )
    if not rows:
        return

    from oerp_custom.overrides.purchase_order import _item_tax_rate_json

    out["item_tax_template"] = rows[0] or None
    out["item_tax_rate"] = _item_tax_rate_json(rows[0])


def apply_blanket_order_tax(ctx, out):
    # with blanket order row check
    if not isinstance(ctx, dict) or not out:
        return

    if (
        ctx.get("doctype") != "Purchase Order"
        or not ctx.get("blanket_order")
        or not ctx.get("item_code")
    ):
        return

    from oerp_custom.overrides.blanket_order_rows import (
        get_bo_rows,
        matching_rows
    )

    from oerp_custom.overrides.purchase_order import (
        _item_tax_rate_json
    )

    frappe.get_doc(
        "Blanket Order",
        ctx["blanket_order"]
    ).check_permission("read")

    matches = matching_rows(
        ctx,
        get_bo_rows([ctx["blanket_order"]])
    )

    if len(matches) != 1:
        return

    template = (
        matches[0].custom_item_tax_template
        or None
    )

    out["item_tax_template"] = template
    out["item_tax_rate"] = (
        _item_tax_rate_json(template)
    )