# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Server-side rules for Purchase Order.

Vendor Contract on Purchase Order Item
--------------------------------------
The grid query in oerp_custom.queries only shapes the dropdown. Anything that
does not go through the form (REST API, Data Import, bench console) can still
write a contract belonging to a different supplier, or one that does not carry
the row's item, so the same two conditions are re-checked here on validate.

This does not police which items may be ordered. An item with no contract is
perfectly fine; its row simply keeps a blank contract. The only thing rejected
is a contract that contradicts the row it sits on.

Where a row leaves the contract blank and exactly one of the supplier's live
contracts carries that item, it is filled in here, so API-created orders end
up with the same reference the form would have set.

Batched queries only: two lookups regardless of item row count.

Blanket Order -> Purchase Order
-------------------------------
- make_purchase_order_from_blanket_order: carries the Blanket Order's
  service_type into purchase_type (overrides ERPNext's make_order).
- get_blanket_order_balances: remaining qty for the full-qty confirmation in
  public/js/purchase_order.js.
- validate_blanket_order_rate: rate on Blanket Order rows cannot be changed.
- prefix_blanket_order_po_name: BLR- in front of the serial number in the
  PO name, e.g. Supplier-BLR-PUR-ORD-2026-00099-2026-12-01.
- validate_po_date_within_blanket_order: on submit, the PO Date must fall
  inside the Blanket Order's From/To dates and the linked Vendor Contract's
  Start/End dates.
- Item Tax Template: on rows from a Blanket Order, item_tax_template is the
  Blanket Order row's custom_item_tax_template, or blank if that is blank.
  The Item's own default tax template is NOT used for these rows. Applied
  when the PO is mapped and again on every save (PurchaseOrderBlanketOrderMixin,
  registered via extend_doctype_class), before ERPNext computes the totals.
- update_blanket_order_ordered_value: on submit, cancel and Update Items,
  Blanket Order Item.custom_ordered_value = sum of net_amount of submitted PO
  rows against that Blanket Order + item (the value twin of ERPNext's ordered_qty).
"""

import json
import re

import frappe
from erpnext.manufacturing.doctype.blanket_order.blanket_order import (
    make_order as _erpnext_make_order,
)
from frappe import _
from frappe.utils import flt, formatdate, getdate

from oerp_custom.queries import _live_contracts_for

# Fieldname of the Link (to Vendor Contract) custom field on Purchase Order Item.
CONTRACT_FIELD = "custom_vendor_contract"

# Blanket Order service_type -> Purchase Order purchase_type.
# Keep in sync with BO_TO_PO_TYPE in public/js/purchase_order.js
# BO_TO_PO_TYPE = {
# 	"Material": "Material",
# 	"Service": "Service",
# 	"Hiring": "Hiring",
# 	"Assets": "Assets",
# }

BO_TO_PO_TYPE = {
    "Material": "Material",
    "Service": "Service",
    "Hiring": "Service",
    "Assets": "Asset",
    "Asset": "Asset",
}

# A PO made from a Blanket Order gets this in front of its serial number.
BLANKET_ORDER_PREFIX = "BLR-"
# Serial part of a PO name, e.g. PUR-ORD-2026-00099 / PUR-SER-2026-0012 / PUR-CON-2026-0003
PO_SERIAL_RE = re.compile(r"PUR-(?:ORD|SER|CON)-\d{4}-\d+")


# ---------------------------------------------------------------------------
# Vendor Contract
# ---------------------------------------------------------------------------


def validate_contract_scope(doc, method=None):
    rows = doc.get("items") or []
    if not rows:
        return

    if not doc.supplier:
        # Nothing to match against - drop stale links rather than leave a
        # contract pointing at a supplier this order no longer names.
        for row in rows:
            row.set(CONTRACT_FIELD, None)
        return

    contracts = _live_contracts_for(doc.supplier)

    if not contracts:
        _reject_orphans(doc, rows)
        return

    _apply_contracts(doc, rows, _contracts_by_item(contracts))


def _reject_orphans(doc, rows):
    """Supplier has no live contract at all, so no row may name one."""
    named = [
        _("Row {0}: {1}").format(row.idx, row.get(CONTRACT_FIELD))
        for row in rows
        if row.get(CONTRACT_FIELD)
    ]

    if named:
        frappe.throw(
            _("Supplier {0} has no submitted Vendor Contract in force today, "
              "so these rows cannot reference one:<br>{1}").format(
                frappe.bold(doc.supplier), "<br>".join(named)
            ),
            title=_("No Active Vendor Contract"),
        )


def _contracts_by_item(contracts):
    """{item_code: [contract, ...]} across the supplier's live contracts.

    distinct=True: a Hiring contract can have the same item on more than one row
    (one per vehicle/Reg. No.) -- without it, that contract would appear several
    times for the same item, making _apply_contracts' "exactly one eligible
    contract" auto-fill never fire even though there's really just one contract.
    """
    rows = frappe.get_all(
        "Vendor Contract Items Table",
        filters={"parent": ("in", contracts), "parenttype": "Vendor Contract"},
        fields=["parent", "item"],
        distinct=True,
    )

    mapping = {}
    for row in rows:
        mapping.setdefault(row.item, []).append(row.parent)
    return mapping


def _apply_contracts(doc, rows, by_item):
    mismatched = []

    for row in rows:
        if not row.item_code:
            row.set(CONTRACT_FIELD, None)
            continue

        eligible = by_item.get(row.item_code, [])
        selected = row.get(CONTRACT_FIELD)

        if selected:
            if selected not in eligible:
                mismatched.append(
                    _("Row {0}: {1} is not on contract {2}").format(
                        row.idx, row.item_code, selected
                    )
                )
        elif len(eligible) == 1:
            # Only one live contract covers this item - no reason to make
            # anyone pick it by hand.
            row.set(CONTRACT_FIELD, eligible[0])

    if mismatched:
        frappe.throw(
            _("The Vendor Contract on these rows does not cover the row's item "
              "for supplier {0}, or is not in force today:<br>{1}").format(
                frappe.bold(doc.supplier), "<br>".join(mismatched)
            ),
            title=_("Contract Mismatch"),
        )


# ---------------------------------------------------------------------------
# Blanket Order
# ---------------------------------------------------------------------------


@frappe.whitelist()
def make_purchase_order_from_blanket_order_old_good(source_name):
    """Blanket Order > Create > Purchase Order: carry service_type into purchase_type."""
    target = _erpnext_make_order(source_name)

    if target.doctype == "Purchase Order":
        from oerp_custom.overrides.blanket_order import SERVICE_TYPE_FIELD

        service_type, vendor_contract = frappe.db.get_value(
            "Blanket Order", source_name, [SERVICE_TYPE_FIELD, CONTRACT_FIELD]
        )
        # Carry the Blanket Order's Vendor Contract onto every row -- otherwise it's only
        # auto-filled when exactly one live contract covers the item, and a Hiring PO
        # without it can't be picked on an Equipment Timesheet / Hiring Receipt.
        if vendor_contract:
            for row in target.get("items") or []:
                if not row.get(CONTRACT_FIELD):
                    row.set(CONTRACT_FIELD, vendor_contract)

        purchase_type = BO_TO_PO_TYPE.get(service_type)
        if purchase_type and purchase_type in _purchase_type_options():
            target.purchase_type = purchase_type

        # VAT per item as on the Blanket Order, not the Item's default.
        if apply_blanket_order_item_tax(target):
            target.calculate_taxes_and_totals()

    return target


@frappe.whitelist()
def make_purchase_order_from_blanket_order_old1(source_name):
    target = _erpnext_make_order(source_name)

    if target.doctype != "Purchase Order":
        return target

    bo = frappe.get_doc("Blanket Order", source_name)

    vendor_contract = (
        bo.get("vendor_contract")
        or bo.get("custom_vendor_contract")
    )

    contract_type = bo.get("service_type")
    service_type = None

    if vendor_contract:
        vc = frappe.db.get_value(
            "Vendor Contract",
            vendor_contract,
            [
                "service_type",
                "type_of_service",
                "company"
            ],
            as_dict=True
        )

        if not vc:
            frappe.throw(
                _("Vendor Contract {0} does not exist.").format(
                    vendor_contract
                )
            )

        if vc.company != bo.company:
            frappe.throw(
                _(
                    "Vendor Contract {0} does not belong to company {1}."
                ).format(
                    vendor_contract,
                    bo.company
                )
            )

        contract_type = vc.service_type
        service_type = vc.type_of_service

        for row in target.get("items") or []:
            row.set(CONTRACT_FIELD, vendor_contract)

    contract_type = (contract_type or "").strip()

    purchase_type = BO_TO_PO_TYPE.get(contract_type)

    allowed = _purchase_type_options()

    if contract_type and not purchase_type:
        frappe.throw(
            _("Unsupported Contract Type: {0}").format(
                contract_type
            )
        )

    if purchase_type:
        if purchase_type not in allowed:
            frappe.throw(
                _(
                    "Purchase Type {0} is not configured. "
                    "Available Purchase Types: {1}"
                ).format(
                    purchase_type,
                    ", ".join(allowed)
                )
            )

        target.purchase_type = purchase_type

    target.custom_service_type = None

    if contract_type == "Service":
        if service_type and not frappe.db.exists(
            "Item Group",
            service_type
        ):
            frappe.throw(
                _(
                    "Vendor Contract Service Type {0} "
                    "is not a valid Item Group."
                ).format(service_type)
            )

        target.custom_service_type = service_type

    if apply_blanket_order_item_tax(target):
        target.calculate_taxes_and_totals()

    return target

@frappe.whitelist()
def make_purchase_order_from_blanket_order_good_24th(source_name):
    target = _erpnext_make_order(source_name)

    if target.doctype != "Purchase Order":
        return target

    bo = frappe.get_doc("Blanket Order", source_name)

    vendor_contract = (
        bo.get("vendor_contract")
        or bo.get("custom_vendor_contract")
    )

    contract_type = bo.get("service_type")
    service_type = None

    if vendor_contract:
        vc = frappe.db.get_value(
            "Vendor Contract",
            vendor_contract,
            [
                "service_type",
                "type_of_service",
                "company"
            ],
            as_dict=True
        )

        if not vc:
            frappe.throw(
                _("Vendor Contract {0} does not exist.").format(
                    vendor_contract
                )
            )

        if vc.company != bo.company:
            frappe.throw(
                _(
                    "Vendor Contract {0} does not belong to company {1}."
                ).format(
                    vendor_contract,
                    bo.company
                )
            )

        contract_type = vc.service_type
        service_type = vc.type_of_service

        for row in target.get("items") or []:
            row.set(CONTRACT_FIELD, vendor_contract)

    contract_type = (contract_type or "").strip()

    purchase_type = BO_TO_PO_TYPE.get(contract_type)

    allowed = _purchase_type_options()

    if contract_type and not purchase_type:
        frappe.throw(
            _("Unsupported Contract Type: {0}").format(
                contract_type
            )
        )

    if purchase_type:
        if purchase_type not in allowed:
            frappe.throw(
                _(
                    "Purchase Type {0} is not configured. "
                    "Available Purchase Types: {1}"
                ).format(
                    purchase_type,
                    ", ".join(allowed)
                )
            )

        target.purchase_type = purchase_type

    target.custom_service_type = None
    target.custom_from_transport_module = 0

    if contract_type == "Hiring":
        hiring_service_type = "Vehicle/Equipment Hiring"

        if not frappe.db.exists(
            "Item Group",
            hiring_service_type
        ):
            frappe.throw(
                _("Item Group {0} does not exist.").format(
                    hiring_service_type
                )
            )

        target.custom_from_transport_module = 1
        target.custom_service_type = hiring_service_type

    elif contract_type == "Service":
        if service_type and not frappe.db.exists(
            "Item Group",
            service_type
        ):
            frappe.throw(
                _(
                    "Vendor Contract Service Type {0} "
                    "is not a valid Item Group."
                ).format(service_type)
            )

        target.custom_service_type = service_type

    if apply_blanket_order_item_tax(target):
        target.calculate_taxes_and_totals()

    return target


@frappe.whitelist()
def make_purchase_order_from_blanket_order(source_name):
	# with check on blanket order row
    from oerp_custom.overrides.blanket_order_rows import (
        map_purchase_order
    )

    args = frappe.flags.args or {}

    if (
        args.get("doctype")
        and args.get("doctype") != "Purchase Order"
    ):
        return _erpnext_make_order(source_name)

    target = map_purchase_order(source_name)

    bo = frappe.get_doc(
        "Blanket Order",
        source_name
    )

    vendor_contract = (
        bo.get("vendor_contract")
        or bo.get("custom_vendor_contract")
    )

    contract_type = bo.get("service_type")
    service_type = None

    if vendor_contract:
        vc = frappe.db.get_value(
            "Vendor Contract",
            vendor_contract,
            [
                "service_type",
                "type_of_service",
                "company"
            ],
            as_dict=True
        )

        if not vc:
            frappe.throw(
                _("Vendor Contract {0} does not exist.").format(
                    vendor_contract
                )
            )

        if vc.company != bo.company:
            frappe.throw(
                _(
                    "Vendor Contract {0} does not belong "
                    "to company {1}."
                ).format(
                    vendor_contract,
                    bo.company
                )
            )

        contract_type = vc.service_type
        service_type = vc.type_of_service

        for row in target.get("items") or []:
            row.set(
                CONTRACT_FIELD,
                vendor_contract
            )

    contract_type = (contract_type or "").strip()

    purchase_type = BO_TO_PO_TYPE.get(contract_type)

    allowed = _purchase_type_options()

    if contract_type and not purchase_type:
        frappe.throw(
            _("Unsupported Contract Type: {0}").format(
                contract_type
            )
        )

    if purchase_type:
        if purchase_type not in allowed:
            frappe.throw(
                _(
                    "Purchase Type {0} is not configured. "
                    "Available Purchase Types: {1}"
                ).format(
                    purchase_type,
                    ", ".join(allowed)
                )
            )

        target.purchase_type = purchase_type

    target.custom_service_type = None
    target.custom_from_transport_module = 0

    if contract_type == "Hiring":
        hiring_service_type = "Vehicle/Equipment Hiring"

        if not frappe.db.exists(
            "Item Group",
            hiring_service_type
        ):
            frappe.throw(
                _("Item Group {0} does not exist.").format(
                    hiring_service_type
                )
            )

        target.custom_from_transport_module = 1
        target.custom_service_type = hiring_service_type

    elif contract_type == "Service":
        if service_type and not frappe.db.exists(
            "Item Group",
            service_type
        ):
            frappe.throw(
                _(
                    "Vendor Contract Service Type {0} "
                    "is not a valid Item Group."
                ).format(service_type)
            )

        target.custom_service_type = service_type

    if apply_blanket_order_item_tax(target):
        target.calculate_taxes_and_totals()

    return target


def _purchase_type_options_old_good():
    df = frappe.get_meta("Purchase Order").get_field("purchase_type")
    return (df.options or "").split("\n") if df else []

def _purchase_type_options_old1():
    df = frappe.get_meta("Purchase Order").get_field(
        "purchase_type"
    )

    if not df:
        return []

    return [
        option.strip()
        for option in (df.options or "").splitlines()
        if option.strip()
    ]


def _purchase_type_options():
    df = frappe.get_meta("Purchase Order").get_field(
        "purchase_type"
    )

    if not df:
        return []

    return [
        option.strip()
        for option in (df.options or "").splitlines()
        if option.strip()
    ]

@frappe.whitelist()
def get_blanket_order_balances_old(blanket_orders):
    """Qty and ordered_qty per item, for the full-qty confirmation on the PO form."""
    blanket_orders = list(set(frappe.parse_json(blanket_orders) or []))
    for bo in blanket_orders:
        frappe.has_permission("Blanket Order", "read", bo, throw=True)

    if not blanket_orders:
        return []

    return frappe.get_all(
        "Blanket Order Item",
        filters={"parent": ["in", blanket_orders], "parenttype": "Blanket Order"},
        fields=["parent", "item_code", "qty", "ordered_qty"],
    )

@frappe.whitelist()
def get_blanket_order_balances(blanket_orders):
	# with blanked order row check
    from oerp_custom.overrides.blanket_order_rows import (
        balances
    )

    result = []

    blanket_orders = sorted(
        set(frappe.parse_json(blanket_orders) or [])
    )

    for name in blanket_orders:
        bo = frappe.get_doc(
            "Blanket Order",
            name
        )

        bo.check_permission("read")

        if bo.blanket_order_type != "Purchasing":
            frappe.throw(
                _("Use a Purchasing Blanket Order.")
            )

        result.extend(
            balances(name)
        )

    return result

def validate_blanket_order_rate(doc, method=None):
    """Rate and Price List Rate on Blanket Order rows are fixed; the form locks them, this covers
    API/import. Price List Rate is reset to the Blanket Order rate (it doesn't drive the amount)."""
    changed = []
    for row in doc.get("items") or []:
        if not row.get("blanket_order") or row.get("blanket_order_rate") is None:
            continue
        precision = row.precision("rate")
        if flt(row.price_list_rate, precision) != flt(row.blanket_order_rate, precision):
            row.price_list_rate = row.blanket_order_rate
            row.base_price_list_rate = flt(row.blanket_order_rate) * flt(doc.conversion_rate or 1)
        if flt(row.rate, precision) != flt(row.blanket_order_rate, precision):
            changed.append(
                _("Row {0}: {1} rate {2} differs from Blanket Order {3} rate {4}").format(
                    row.idx, row.item_code, row.rate, row.blanket_order, row.blanket_order_rate
                )
            )

    if changed:
        frappe.throw("<br>".join(changed), title=_("Blanket Order Rate Locked"))


def prefix_blanket_order_po_name(doc, method=None):
    """PO from a Blanket Order: put BLR- in front of the serial number in its name.

    Runs in validate on insert: the name is already set, nothing is in the DB yet.
    Supplier-PUR-ORD-2026-00099-2026-12-01 -> Supplier-BLR-PUR-ORD-2026-00099-2026-12-01
    """
    if not doc.flags.in_insert:
        return
    if not any(row.get("blanket_order") for row in doc.get("items") or []):
        return
    if BLANKET_ORDER_PREFIX + "PUR-" in doc.name:
        return  # already prefixed

    match = PO_SERIAL_RE.search(doc.name)
    if match:
        doc.name = doc.name[: match.start()] + BLANKET_ORDER_PREFIX + doc.name[match.start():]
    else:
        # Name has no recognisable serial; still mark it as a Blanket Order PO.
        doc.name = BLANKET_ORDER_PREFIX + doc.name

    doc.set_parent_in_children()  # item rows must point at the new name


def validate_po_date_within_blanket_order(doc, method=None):
    """before_submit: PO Date must be inside every linked Blanket Order's period
    and, where the Blanket Order has a Vendor Contract, inside the contract period.
    Drafts can still be saved with any date; only submit is blocked."""
    blanket_orders = sorted(
        {row.blanket_order for row in doc.get("items") or [] if row.get("blanket_order")}
    )
    if not blanket_orders:
        return

    po_date = getdate(doc.transaction_date)
    errors = []

    for bo_name in blanket_orders:
        bo = frappe.db.get_value(
            "Blanket Order", bo_name, ["from_date", "to_date", "custom_vendor_contract"], as_dict=True
        )
        if not bo:
            continue

        periods = [(_("Blanket Order {0}").format(bo_name), bo.from_date, bo.to_date)]

        if bo.custom_vendor_contract:
            vc = frappe.db.get_value(
                "Vendor Contract",
                bo.custom_vendor_contract,
                ["contract_start_date", "contract_end_date"],
                as_dict=True,
            )
            if vc:
                periods.append(
                    (
                        _("Vendor Contract {0}").format(bo.custom_vendor_contract),
                        vc.contract_start_date,
                        vc.contract_end_date,
                    )
                )

        for label, start, end in periods:
            if (start and po_date < getdate(start)) or (end and po_date > getdate(end)):
                errors.append(
                    _("{0}: {1} to {2}").format(
                        label,
                        formatdate(start) if start else "-",
                        formatdate(end) if end else "-",
                    )
                )

    if errors:
        frappe.throw(
            _("PO Date {0} is outside the allowed period:").format(frappe.bold(formatdate(po_date)))
            + "<br>"
            + "<br>".join(errors),
            title=_("PO Date Out of Range"),
        )


# ---------------------------------------------------------------------------
# Item Tax Template from the Blanket Order
# ---------------------------------------------------------------------------


def _item_tax_rate_json(item_tax_template):
    """Same shape ERPNext stores in item_tax_rate: {"account": rate, ...}."""
    if not item_tax_template:
        return "{}"
    rows = frappe.get_all(
        "Item Tax Template Detail",
        filters={"parent": item_tax_template, "parenttype": "Item Tax Template"},
        fields=["tax_type", "tax_rate"],
    )
    return json.dumps({r.tax_type: r.tax_rate for r in rows if r.tax_type})


def apply_blanket_order_item_tax_old(doc):
    """Rows from a Blanket Order take that row's custom_item_tax_template (or none).

    Returns True when a row changed, so the caller can recompute totals.
    """
    rows = [r for r in doc.get("items") or [] if r.get("blanket_order") and r.get("item_code")]
    if not rows:
        return False

    bo_rows = frappe.get_all(
        "Blanket Order Item",
        filters={
            "parent": ["in", list({r.blanket_order for r in rows})],
            "parenttype": "Blanket Order",
        },
        fields=["parent", "item_code", "custom_item_tax_template"],
    )
    wanted_by_key = {
        (b.parent, b.item_code): (b.custom_item_tax_template or None) for b in bo_rows
    }

    rate_cache = {}
    changed = False
    for row in rows:
        key = (row.blanket_order, row.item_code)
        if key not in wanted_by_key:
            continue  # item not on that Blanket Order; ERPNext validates that

        wanted = wanted_by_key[key]
        if not wanted:
            if "zero" not in rate_cache:
                rate_cache["zero"] = _zero_item_tax_template(doc)
            wanted = rate_cache["zero"]
        if wanted not in rate_cache:
            rate_cache[wanted] = _item_tax_rate_json(wanted)
        wanted_rate = rate_cache[wanted]

        if (row.get("item_tax_template") or None) != wanted or (row.get("item_tax_rate") or "{}") != wanted_rate:
            row.item_tax_template = wanted
            row.item_tax_rate = wanted_rate
            changed = True

    return changed


def _zero_item_tax_template(doc):
    """Item Tax Template that keeps a row tax-free on this PO: None when the PO's own tax lines
    are all 0%, else the company's template with 0% on each of those tax accounts."""
    accounts = {
        t.account_head
        for t in doc.get("taxes") or []
        if t.get("account_head") and t.get("charge_type") != "Actual" and flt(t.rate)
    }
    if not accounts:
        return None

    templates = frappe.get_all(
        "Item Tax Template", filters={"company": doc.company, "disabled": 0}, pluck="name"
    )
    rates = {}
    for d in frappe.get_all(
        "Item Tax Template Detail",
        filters={"parenttype": "Item Tax Template", "parent": ["in", templates or [""]]},
        fields=["parent", "tax_type", "tax_rate"],
    ):
        rates.setdefault(d.parent, {})[d.tax_type] = flt(d.tax_rate)
    for name in templates:
        accounts_rates = rates.get(name, {})
        if accounts <= set(accounts_rates) and not any(accounts_rates[a] for a in accounts):
            return name

    frappe.throw(
        _(
            "The Blanket Order has no tax on some items, but this Purchase Order has tax lines ({0}). "
            "Create an Item Tax Template for {1} with 0% on these accounts, or remove the tax lines."
        ).format(", ".join(sorted(accounts)), doc.company),
        title=_("Contract Tax"),
    )


def calculate_contract_taxes_and_totals(doc):
    """ERPNext's calculate_taxes_and_totals, except that rows from a Blanket Order keep the
    contract's Item Tax Template. ERPNext otherwise replaces any template not listed on the Item
    with the Item's own (validate_item_tax_template), i.e. puts the Item's default VAT back."""
    from erpnext.controllers.taxes_and_totals import calculate_taxes_and_totals

    class ContractTaxesAndTotals(calculate_taxes_and_totals):
        def validate_item_tax_template(self):
            held = [
                (row, row.item_tax_template)
                for row in self.doc.items
                if row.get("blanket_order") and row.get("item_tax_template")
            ]
            for row, _template in held:
                row.item_tax_template = None
            try:
                super().validate_item_tax_template()
            finally:
                for row, template in held:
                    row.item_tax_template = template

    ContractTaxesAndTotals(doc)


def apply_blanket_order_item_tax_old1(doc):
    rows = [
        row for row in doc.get("items") or []
        if row.get("blanket_order")
        and row.get("item_code")
    ]

    if not rows:
        return False

    blanket_orders = list({
        row.blanket_order
        for row in rows
    })

    bo_rows = frappe.get_all(
        "Blanket Order Item",
        filters={
            "parent": ["in", blanket_orders],
            "parenttype": "Blanket Order"
        },
        fields=[
            "name",
            "parent",
            "item_code",
            "rate",
            "custom_item_tax_template",
            "custom_cost_center",
            "custom_reg_no"
        ]
    )

    rate_cache = {}
    cost_center_cache = {}
    changed = False

    for row in rows:
        matches = [
            item for item in bo_rows
            if item.parent == row.blanket_order
            and item.item_code == row.item_code
        ]

        if row.get("custom_reg_no"):
            matches = [
                item for item in matches
                if item.custom_reg_no == row.custom_reg_no
            ]

        if not matches:
            frappe.throw(
                _("Row {0}: Item {1} not found in Blanket Order {2}.").format(
                    row.idx,
                    row.item_code,
                    row.blanket_order
                )
            )

        signatures = {
            (
                flt(item.rate),
                item.custom_item_tax_template or "",
                item.custom_cost_center or ""
            )
            for item in matches
        }

        if len(signatures) > 1:
            frappe.throw(
                _("Row {0}: Multiple matching Blanket Order items found for {1}.").format(
                    row.idx,
                    row.item_code
                )
            )

        bo_item = matches[0]

        wanted_template = (
            bo_item.custom_item_tax_template or None
        )

        if wanted_template not in rate_cache:
            rate_cache[wanted_template] = (
                _item_tax_rate_json(wanted_template)
            )

        wanted_tax_rate = rate_cache[wanted_template]

        cost_center = bo_item.custom_cost_center

        if not cost_center:
            vendor_contract = row.get(CONTRACT_FIELD)

            if vendor_contract:
                if vendor_contract not in cost_center_cache:
                    cost_center_cache[vendor_contract] = (
                        frappe.db.get_value(
                            "Vendor Contract",
                            vendor_contract,
                            "cost_center"
                        )
                    )

                cost_center = cost_center_cache[vendor_contract]

        contractual_rate = flt(bo_item.rate)

        values = {
            "price_list_rate": contractual_rate,
            "rate": contractual_rate,
            "blanket_order_rate": contractual_rate,
            "discount_percentage": 0,
            "discount_amount": 0,
            "margin_type": None,
            "margin_rate_or_amount": 0,
            "item_tax_template": wanted_template,
            "item_tax_rate": wanted_tax_rate
        }

        if cost_center:
            values["cost_center"] = cost_center

        if not wanted_template:
            values["vat_code"] = "OS"

        for fieldname, value in values.items():
            if not row.meta.has_field(fieldname):
                continue

            if row.get(fieldname) != value:
                row.set(fieldname, value)
                changed = True

    return changed


def apply_blanket_order_item_tax_old(doc):
    rows = [
        row for row in doc.get("items") or []
        if row.get("blanket_order")
        and row.get("item_code")
    ]

    if not rows:
        return False

    blanket_orders = list({
        row.blanket_order
        for row in rows
    })

    bo_rows = frappe.get_all(
        "Blanket Order Item",
        filters={
            "parent": ["in", blanket_orders],
            "parenttype": "Blanket Order"
        },
        fields=[
            "name",
            "parent",
            "item_code",
            "rate",
            "custom_item_tax_template",
            "custom_cost_center",
            "custom_reg_no"
        ]
    )

    rate_cache = {}
    cost_center_cache = {}
    changed = False

    for row in rows:
        matches = [
            item for item in bo_rows
            if item.parent == row.blanket_order
            and item.item_code == row.item_code
        ]

        if row.get("custom_reg_no"):
            matches = [
                item for item in matches
                if item.custom_reg_no == row.custom_reg_no
            ]

        if not matches:
            frappe.throw(
                _(
                    "Row {0}: Item {1} was not found "
                    "in Blanket Order {2}."
                ).format(
                    row.idx,
                    row.item_code,
                    row.blanket_order
                )
            )

        signatures = {
            (
                flt(item.rate),
                item.custom_item_tax_template or "",
                item.custom_cost_center or ""
            )
            for item in matches
        }

        if len(signatures) > 1:
            frappe.throw(
                _(
                    "Row {0}: Unable to identify the correct "
                    "Blanket Order item for {1}."
                ).format(
                    row.idx,
                    row.item_code
                )
            )

        bo_item = matches[0]

        wanted_template = (
            bo_item.custom_item_tax_template or None
        )

        if not wanted_template:
            # untaxed on the contract: stays untaxed even if the PO has its own tax lines
            if "zero" not in rate_cache:
                rate_cache["zero"] = _zero_item_tax_template(doc)
            wanted_template = rate_cache["zero"]

        if wanted_template not in rate_cache:
            rate_cache[wanted_template] = (
                _item_tax_rate_json(wanted_template)
            )

        wanted_tax_rate = rate_cache[wanted_template]

        cost_center = bo_item.custom_cost_center

        if not cost_center:
            vendor_contract = row.get(CONTRACT_FIELD)

            if vendor_contract:
                if vendor_contract not in cost_center_cache:
                    cost_center_cache[vendor_contract] = (
                        frappe.db.get_value(
                            "Vendor Contract",
                            vendor_contract,
                            "cost_center"
                        )
                    )

                cost_center = cost_center_cache[vendor_contract]

        contractual_rate = flt(bo_item.rate)

        values = {
            "price_list_rate": contractual_rate,
            "rate": contractual_rate,
            "blanket_order_rate": contractual_rate,
            "discount_percentage": 0,
            "discount_amount": 0,
            "margin_type": None,
            "margin_rate_or_amount": 0,
            "item_tax_template": wanted_template,
            "item_tax_rate": wanted_tax_rate
        }

        if cost_center:
            values["cost_center"] = cost_center

        for fieldname, value in values.items():
            if not row.meta.has_field(fieldname):
                continue

            if row.get(fieldname) != value:
                row.set(fieldname, value)
                changed = True

    return changed


def apply_blanket_order_item_tax(doc):
	# with blanket order row check
    from oerp_custom.overrides.blanket_order_rows import (
        ROW_FIELD,
        get_bo_rows,
        resolve_row
    )

    rows = [
        row for row in doc.get("items") or []
        if row.get("blanket_order")
        and row.get("item_code")
    ]

    if not rows:
        return False

    bo_rows = get_bo_rows({
        row.blanket_order
        for row in rows
    })

    rate_cache = {}
    cost_center_cache = {}
    changed = False

    for row in rows:
        bo_item = resolve_row(row, bo_rows)

        row.set(ROW_FIELD, bo_item.name)
        row.against_blanket_order = 1

        wanted_template = (
            bo_item.custom_item_tax_template or None
        )

        if not wanted_template:
            if "zero" not in rate_cache:
                rate_cache["zero"] = (
                    _zero_item_tax_template(doc)
                )

            wanted_template = rate_cache["zero"]

        if wanted_template not in rate_cache:
            rate_cache[wanted_template] = (
                _item_tax_rate_json(wanted_template)
            )

        wanted_tax_rate = rate_cache[wanted_template]

        cost_center = bo_item.custom_cost_center

        if not cost_center:
            vendor_contract = row.get(CONTRACT_FIELD)

            if vendor_contract:
                if vendor_contract not in cost_center_cache:
                    cost_center_cache[vendor_contract] = (
                        frappe.db.get_value(
                            "Vendor Contract",
                            vendor_contract,
                            "cost_center"
                        )
                    )

                cost_center = cost_center_cache[vendor_contract]

        contractual_rate = flt(bo_item.rate)

        values = {
            "price_list_rate": contractual_rate,
            "rate": contractual_rate,
            "blanket_order_rate": contractual_rate,
            "discount_percentage": 0,
            "discount_amount": 0,
            "margin_type": None,
            "margin_rate_or_amount": 0,
            "item_tax_template": wanted_template,
            "item_tax_rate": wanted_tax_rate
        }

        if cost_center:
            values["cost_center"] = cost_center

        for fieldname, value in values.items():
            if not row.meta.has_field(fieldname):
                continue

            if row.get(fieldname) != value:
                row.set(fieldname, value)
                changed = True

    return changed

class PurchaseOrderBlanketOrderMixin:
    """Registered in hooks.py via extend_doctype_class for Purchase Order.

    ERPNext's set_missing_item_details (run on every save, before totals) fills
    a blank item_tax_template from the Item's defaults and always rewrites
    item_tax_rate. Re-apply the Blanket Order's template right after it, so
    the totals ERPNext computes next already use the right VAT.
    """

    def set_missing_item_details(self, for_validate=False):
        super().set_missing_item_details(for_validate)
        apply_blanket_order_item_tax(self)


# ---------------------------------------------------------------------------
# Blanket Order Item.custom_ordered_value
# ---------------------------------------------------------------------------


def update_blanket_order_ordered_value(doc, method=None):
    """on_submit / on_cancel / on_update_after_submit of Purchase Order.

    Recomputes from all submitted POs (not += / -=), so submit, cancel, amend
    and "Update Items" (rate/qty changed, rows added or removed) all end up
    correct, and re-running it is harmless.
    """
    blanket_orders = {r.blanket_order for r in doc.get("items") or [] if r.get("blanket_order")}

    # Rows removed through "Update Items" are no longer in doc.items.
    before = doc.get_doc_before_save()
    if before:
        blanket_orders |= {r.blanket_order for r in before.get("items") or [] if r.get("blanket_order")}

    if blanket_orders:
        recompute_blanket_order_ordered_value(blanket_orders)


def recompute_blanket_order_ordered_value_old(blanket_orders):
    blanket_orders = list(blanket_orders)

    totals = frappe.db.sql(
        """
        select poi.blanket_order, poi.item_code, sum(poi.net_amount) as ordered_value
        from `tabPurchase Order Item` poi
        inner join `tabPurchase Order` po on po.name = poi.parent
        where po.docstatus = 1
            and poi.blanket_order in %(blanket_orders)s
        group by poi.blanket_order, poi.item_code
        """,
        {"blanket_orders": blanket_orders},
        as_dict=True,
    )
    value_by_key = {(t.blanket_order, t.item_code): flt(t.ordered_value) for t in totals}

    bo_rows = frappe.get_all(
        "Blanket Order Item",
        filters={"parent": ["in", blanket_orders], "parenttype": "Blanket Order"},
        fields=["name", "parent", "item_code", "custom_ordered_value"],
    )
    for row in bo_rows:
        value = value_by_key.get((row.parent, row.item_code), 0.0)
        if flt(row.custom_ordered_value) != value:
            # Blanket Order is submitted; write the child row directly.
            frappe.db.set_value(
                "Blanket Order Item", row.name, "custom_ordered_value", value, update_modified=False
            )


def recompute_blanket_order_ordered_value(blanket_orders):
	# with blanket order row check
    from oerp_custom.overrides.blanket_order_rows import (
        sync_balances
    )

    sync_balances(blanket_orders)


def get_dashboard_data(data):
    """Purchase Order > Connections: Equipment Timesheets and Hiring Receipts raised against
    this PO (both link it through their own purchase_order field, the dashboard's default)."""
    data.setdefault("transactions", []).append(
        {"label": _("Hiring"), "items": ["Equipment Timesheet", "Hiring Receipt"]}
    )
    return data


def set_contract_po_taxes(doc):
    items = [
        row for row in doc.get("items") or []
        if row.get("item_code")
    ]

    if not items:
        return

    if not all(
        row.get("blanket_order")
        for row in items
    ):
        return

    if any(
        row.get("item_tax_template")
        for row in items
    ):
        return

    doc.taxes_and_charges = None
    doc.set("taxes", [])
    doc.set("item_wise_tax_details", [])


def enforce_contract_po_details(doc, method=None):
    """before_save / before_submit of Purchase Order: re-apply the Blanket Order's rate, cost
    center and tax on contract rows, recompute totals (contract-aware, see
    PurchaseOrderVariationMixin.calculate_taxes_and_totals) and, with purchase_addons installed,
    its per-item amount with VAT."""
    if not any(row.get("blanket_order") for row in doc.get("items") or []):
        return

    apply_blanket_order_item_tax(doc)
    set_contract_po_taxes(doc)
    doc.calculate_taxes_and_totals()

    if "purchase_addons" in frappe.get_installed_apps():
        from purchase_addons.doctype_functions.purchase_vat import calculate_po_item_amount_with_vat

        calculate_po_item_amount_with_vat(doc)
