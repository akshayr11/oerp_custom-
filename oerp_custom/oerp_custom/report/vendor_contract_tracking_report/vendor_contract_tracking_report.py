# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

# Copyright (c) 2026, Webware and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate


def execute(filters=None):
    filters = frappe._dict(filters or {})

    validate_filters(filters)

    columns = get_columns()
    data = get_data(filters)

    return columns, data


def validate_filters(filters):
    if not filters.company:
        frappe.throw(_("Please select a Company."))

    if (
        filters.from_date
        and filters.to_date
        and getdate(filters.from_date) > getdate(filters.to_date)
    ):
        frappe.throw(
            _("From Date cannot be greater than To Date.")
        )


def get_columns():
    return [
        {
            "label": _("Transaction"),
            "fieldname": "transaction",
            "fieldtype": "Data",
            "width": 350,
        },
        {
            "label": _("Document Type"),
            "fieldname": "document_type",
            "fieldtype": "Link",
            "options": "DocType",
            "width": 150,
        },
        {
            "label": _("Document Reference"),
            "fieldname": "document_reference",
            "fieldtype": "Dynamic Link",
            "options": "document_type",
            "width": 230,
        },
        {
            "label": _("Contract Number"),
            "fieldname": "contract_no",
            "fieldtype": "Data",
            "width": 160,
        },
        {
            "label": _("Date"),
            "fieldname": "transaction_date",
            "fieldtype": "Date",
            "width": 110,
        },
        {
            "label": _("Supplier"),
            "fieldname": "supplier",
            "fieldtype": "Link",
            "options": "Supplier",
            "width": 180,
        },
        {
            "label": _("Contract Type"),
            "fieldname": "contract_type",
            "fieldtype": "Data",
            "width": 120,
        },
        {
            "label": _("Variation No."),
            "fieldname": "variation_no",
            "fieldtype": "Int",
            "width": 110,
        },
        {
            "label": _("Quantity"),
            "fieldname": "qty",
            "fieldtype": "Float",
            "width": 100,
        },
        {
            "label": _("UOM"),
            "fieldname": "uom",
            "fieldtype": "Link",
            "options": "UOM",
            "width": 90,
        },
        {
            "label": _("Amount"),
            "fieldname": "amount",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 140,
        },
        {
            "label": _("Currency"),
            "fieldname": "currency",
            "fieldtype": "Link",
            "options": "Currency",
            "width": 90,
        },
        {
            "label": _("Status"),
            "fieldname": "status",
            "fieldtype": "Data",
            "width": 140,
        },
        {
            "label": _("Remarks"),
            "fieldname": "remarks",
            "fieldtype": "Data",
            "width": 300,
        },
    ]


def get_data(filters):
    data = []

    contracts = get_vendor_contracts(filters)

    if not contracts:
        return data

    grouped_contracts = defaultdict(list)

    for contract in contracts:
        root_contract = (
            contract.custom_original_vendor_contract
            or contract.name
        )

        grouped_contracts[root_contract].append(contract)

    selected_root = None

    if filters.vendor_contract:
        selected_contract = next(
            (
                contract
                for contract in contracts
                if contract.name == filters.vendor_contract
            ),
            None,
        )

        if not selected_contract:
            return data

        selected_root = (
            selected_contract.custom_original_vendor_contract
            or selected_contract.name
        )

    company_currency = frappe.get_cached_value(
        "Company",
        filters.company,
        "default_currency",
    )

    for root_name, contract_list in grouped_contracts.items():

        if selected_root and root_name != selected_root:
            continue

        original = next(
            (
                contract
                for contract in contract_list
                if contract.name == root_name
            ),
            None,
        )

        if not original:
            continue

        contract_list.sort(
            key=lambda contract: (
                cint(contract.custom_variation_number),
                str(contract.creation or ""),
                contract.name,
            )
        )

        active_contracts = [
            contract
            for contract in contract_list
            if contract.custom_contract_status != "Superseded"
        ]

        current = (
            active_contracts[-1]
            if active_contracts
            else contract_list[-1]
        )

        variations = get_contract_variations(
            original,
            filters.company,
        )

        original_start_date = get_original_start_date(
            original,
            variations,
        )

        if not matches_date_filters(
            original_start_date,
            filters,
        ):
            continue

        build_contract_tree(
            data=data,
            original=original,
            current=current,
            contracts=contract_list,
            variations=variations,
            company_currency=company_currency,
            company=filters.company,
        )

    return data


def get_vendor_contracts(filters):
    conditions = {
        "company": filters.company,
        "docstatus": 1,
    }

    if filters.supplier:
        conditions["vendor"] = filters.supplier

    return frappe.get_list(
        "Vendor Contract",
        filters=conditions,
        fields=[
            "name",
            "creation",
            "company",
            "vendor",
            "material_request",
            "contract_no",
            "service_type",
            "type_of_service",
            "contract_start_date",
            "contract_end_date",
            "contract_value",
            "custom_contract_currency",
            "custom_contract_status",
            "custom_is_variation_contract",
            "custom_original_vendor_contract",
            "custom_previous_vendor_contract",
            "custom_variation_material_request",
            "custom_variation_number",
        ],
        order_by="contract_start_date desc, creation asc",
        limit_page_length=0,
    )


def get_contract_variations(original, company):
    return frappe.get_list(
        "Material Request",
        filters={
            "company": company,
            "docstatus": ["<", 2],
            "custom_is_contract_variation": 1,
            "custom_original_vendor_contract": original.name,
        },
        fields=[
            "name",
            "docstatus",
            "transaction_date",
            "workflow_state",
            "status",
            "custom_variation_number",
            "custom_variation_type",
            "custom_variation_reason",
            "custom_variation_currency",
            "custom_previous_start_date",
            "custom_previous_end_date",
            "custom_revised_start_date",
            "custom_revised_end_date",
            "custom_previous_contract_value",
            "custom_revised_contract_value",
            "custom_net_variation_value",
            "custom_variation_applied",
            "custom_resulting_vendor_contract",
            "custom_resulting_blanket_order",
        ],
        order_by="custom_variation_number asc, creation asc",
        limit_page_length=0,
    )


def get_original_start_date(original, variations):
    for variation in variations:
        if (
            variation.docstatus == 1
            and cint(variation.custom_variation_applied)
            and variation.custom_previous_start_date
        ):
            return variation.custom_previous_start_date

    return original.contract_start_date


def matches_date_filters(start_date, filters):
    if not start_date:
        return not (filters.from_date or filters.to_date)

    start_date = getdate(start_date)

    if (
        filters.from_date
        and start_date < getdate(filters.from_date)
    ):
        return False

    if (
        filters.to_date
        and start_date > getdate(filters.to_date)
    ):
        return False

    return True


def get_material_request(name):
    if not name:
        return None

    rows = frappe.get_list(
        "Material Request",
        filters={
            "name": name,
            "docstatus": ["<", 2],
        },
        fields=[
            "name",
            "transaction_date",
            "workflow_state",
            "status",
        ],
        limit_page_length=1,
    )

    return rows[0] if rows else None


def get_blanket_orders(contract_names, company):
    if not contract_names:
        return []

    return frappe.get_list(
        "Blanket Order",
        filters={
            "company": company,
            "docstatus": 1,
        },
        or_filters=[
            [
                "vendor_contract",
                "in",
                contract_names,
            ],
            [
                "custom_vendor_contract",
                "in",
                contract_names,
            ],
        ],
        fields=[
            "name",
            "vendor_contract",
            "custom_vendor_contract",
            "from_date",
            "to_date",
            "custom_variation_number",
            "custom_is_variation",
            "custom_is_superseded",
        ],
        order_by="creation asc",
        limit_page_length=0,
    )


def get_blanket_order_items(blanket_orders):
    if not blanket_orders:
        return {}

    rows = frappe.get_all(
        "Blanket Order Item",
        filters={
            "parent": [
                "in",
                [bo.name for bo in blanket_orders],
            ],
            "parenttype": "Blanket Order",
        },
        fields=[
            "name",
            "parent",
            "item_code",
            "qty",
            "rate",
            "ordered_qty",
            "custom_ordered_value",
        ],
    )

    grouped = defaultdict(list)

    for row in rows:
        grouped[row.parent].append(row)

    return grouped


def get_permitted_documents(
    doctype,
    names,
    company,
    fields,
):
    names = list(set(names or []))

    if not names:
        return {}

    rows = frappe.get_list(
        doctype,
        filters={
            "name": ["in", names],
            "company": company,
            "docstatus": 1,
        },
        fields=fields,
        limit_page_length=0,
    )

    return {
        row.name: row
        for row in rows
    }


def get_purchase_orders(
    blanket_order_names,
    contract_names,
    company,
):
    or_filters = []

    if blanket_order_names:
        or_filters.append([
            "blanket_order",
            "in",
            blanket_order_names,
        ])

    if contract_names:
        or_filters.append([
            "custom_vendor_contract",
            "in",
            contract_names,
        ])

    if not or_filters:
        return {}, []

    items = frappe.get_all(
        "Purchase Order Item",
        filters={
            "parenttype": "Purchase Order",
            "docstatus": 1,
        },
        or_filters=or_filters,
        fields=[
            "name",
            "parent",
            "item_code",
            "uom",
            "qty",
            "rate",
            "net_amount",
            "blanket_order",
            "custom_vendor_contract",
        ],
    )

    orders = get_permitted_documents(
        "Purchase Order",
        [row.parent for row in items],
        company,
        [
            "name",
            "transaction_date",
            "supplier",
            "status",
            "currency",
        ],
    )

    items = [
        row
        for row in items
        if row.parent in orders
    ]

    return orders, items


def get_purchase_receipts(
    purchase_order_names,
    purchase_order_item_names,
    company,
):
    or_filters = []

    if purchase_order_names:
        or_filters.append([
            "purchase_order",
            "in",
            purchase_order_names,
        ])

    if purchase_order_item_names:
        or_filters.append([
            "purchase_order_item",
            "in",
            purchase_order_item_names,
        ])

    if not or_filters:
        return {}, []

    items = frappe.get_all(
        "Purchase Receipt Item",
        filters={
            "parenttype": "Purchase Receipt",
            "docstatus": 1,
        },
        or_filters=or_filters,
        fields=[
            "name",
            "parent",
            "item_code",
            "uom",
            "qty",
            "received_qty",
            "rejected_qty",
            "net_amount",
            "purchase_order",
            "purchase_order_item",
        ],
    )

    receipts = get_permitted_documents(
        "Purchase Receipt",
        [row.parent for row in items],
        company,
        [
            "name",
            "posting_date",
            "supplier",
            "status",
            "currency",
            "is_return",
            "return_against",
        ],
    )

    items = [
        row
        for row in items
        if row.parent in receipts
    ]

    return receipts, items


def get_purchase_invoices(
    purchase_order_names,
    purchase_order_item_names,
    receipt_names,
    receipt_item_names,
    company,
):
    or_filters = []

    if purchase_order_names:
        or_filters.append([
            "purchase_order",
            "in",
            purchase_order_names,
        ])

    if purchase_order_item_names:
        or_filters.append([
            "po_detail",
            "in",
            purchase_order_item_names,
        ])

    if receipt_names:
        or_filters.append([
            "purchase_receipt",
            "in",
            receipt_names,
        ])

    if receipt_item_names:
        or_filters.append([
            "pr_detail",
            "in",
            receipt_item_names,
        ])

    if not or_filters:
        return {}, []

    items = frappe.get_all(
        "Purchase Invoice Item",
        filters={
            "parenttype": "Purchase Invoice",
            "docstatus": 1,
        },
        or_filters=or_filters,
        fields=[
            "name",
            "parent",
            "item_code",
            "uom",
            "qty",
            "net_amount",
            "purchase_order",
            "po_detail",
            "purchase_receipt",
            "pr_detail",
        ],
    )

    invoices = get_permitted_documents(
        "Purchase Invoice",
        [row.parent for row in items],
        company,
        [
            "name",
            "posting_date",
            "supplier",
            "status",
            "currency",
            "is_return",
            "return_against",
        ],
    )

    items = [
        row
        for row in items
        if row.parent in invoices
    ]

    return invoices, items


def add_row(
    data,
    row_id,
    parent_id,
    indent,
    transaction,
    document_type,
    document_reference,
    contract_no=None,
    transaction_date=None,
    supplier=None,
    contract_type=None,
    variation_no=None,
    qty=None,
    uom=None,
    amount=None,
    currency=None,
    status=None,
    remarks=None,
):
    data.append({
        "row_id": row_id,
        "parent_id": parent_id,
        "indent": indent,
        "transaction": transaction,
        "document_type": document_type,
        "document_reference": document_reference,
        "contract_no": contract_no,
        "transaction_date": transaction_date,
        "supplier": supplier,
        "contract_type": contract_type,
        "variation_no": variation_no,
        "qty": qty,
        "uom": uom,
        "amount": amount,
        "currency": currency,
        "status": status,
        "remarks": remarks,
    })

    return row_id


def get_contract_status(contract):
    if contract.custom_contract_status == "Superseded":
        return "Superseded"

    if contract.custom_contract_status == "Closed":
        return "Closed"

    today = getdate(nowdate())

    if (
        contract.contract_end_date
        and getdate(contract.contract_end_date) < today
    ):
        return "Expired"

    if (
        contract.contract_start_date
        and getdate(contract.contract_start_date) > today
    ):
        return "Upcoming"

    return (
        contract.custom_contract_status
        or "Active"
    )


def get_variation_status(variation):
    if variation.docstatus == 1:
        if cint(variation.custom_variation_applied):
            return "Applied"

        return (
            variation.workflow_state
            or "Submitted"
        )

    return (
        variation.workflow_state
        or "Draft"
    )


def get_qty_and_uom(items):
    if not items:
        return None, None

    item_uoms = {
        (
            row.get("item_code"),
            row.get("uom"),
        )
        for row in items
    }

    if len(item_uoms) != 1:
        return None, None

    return (
        sum(flt(row.qty) for row in items),
        items[0].get("uom"),
    )


def get_items_amount(items):
    return sum(
        flt(row.get("net_amount"))
        for row in items
    )


def get_blanket_order_amount(items):
    return sum(
        flt(row.qty) * flt(row.rate)
        for row in items
    )


def build_contract_tree(
    data,
    original,
    current,
    contracts,
    variations,
    company_currency,
    company,
):
    contract_no = (
        original.contract_no
        or original.name
    )

    supplier = original.vendor

    currency = (
        current.custom_contract_currency
        or company_currency
    )

    contract_type = current.service_type

    applied_variations = [
        row
        for row in variations
        if (
            row.docstatus == 1
            and cint(row.custom_variation_applied)
        )
    ]

    root_id = add_row(
        data=data,
        row_id=f"CONTRACT::{original.name}",
        parent_id=None,
        indent=0,
        transaction=contract_no,
        document_type="Vendor Contract",
        document_reference=current.name,
        contract_no=contract_no,
        transaction_date=current.contract_start_date,
        supplier=supplier,
        contract_type=contract_type,
        amount=flt(current.contract_value),
        currency=currency,
        status=get_contract_status(current),
        remarks=_(
            "Current Contract Value | Approved Variations: {0}"
        ).format(len(applied_variations)),
    )

    contract_names = [
        contract.name
        for contract in contracts
    ]

    blanket_orders = get_blanket_orders(
        contract_names,
        company,
    )

    blanket_order_items = get_blanket_order_items(
        blanket_orders
    )

    bo_names = [
        bo.name
        for bo in blanket_orders
    ]

    purchase_orders, po_items = get_purchase_orders(
        bo_names,
        contract_names,
        company,
    )

    purchase_receipts, pr_items = get_purchase_receipts(
        list(purchase_orders),
        [row.name for row in po_items],
        company,
    )

    purchase_invoices, pi_items = get_purchase_invoices(
        list(purchase_orders),
        [row.name for row in po_items],
        list(purchase_receipts),
        [row.name for row in pr_items],
        company,
    )

    bo_by_contract = defaultdict(list)

    for bo in blanket_orders:
        linked_contract = (
            bo.vendor_contract
            or bo.custom_vendor_contract
        )

        bo_by_contract[linked_contract].append(bo)

    context = frappe._dict({
        "contract_no": contract_no,
        "supplier": supplier,
        "contract_type": contract_type,
        "currency": currency,
        "bo_by_contract": bo_by_contract,
        "bo_items": blanket_order_items,
        "purchase_orders": purchase_orders,
        "po_items": po_items,
        "purchase_receipts": purchase_receipts,
        "pr_items": pr_items,
        "purchase_invoices": purchase_invoices,
        "pi_items": pi_items,
    })

    original_mr = get_material_request(
        original.material_request
    )

    original_parent = root_id
    original_indent = 1

    if original_mr:
        original_parent = add_row(
            data=data,
            row_id=f"{root_id}::MR::{original_mr.name}",
            parent_id=root_id,
            indent=1,
            transaction=_("Original Material Request"),
            document_type="Material Request",
            document_reference=original_mr.name,
            contract_no=contract_no,
            transaction_date=original_mr.transaction_date,
            supplier=supplier,
            contract_type=original.service_type,
            variation_no=0,
            status=(
                original_mr.workflow_state
                or original_mr.status
            ),
        )

        original_indent = 2

    add_vendor_contract_branch(
        data,
        original,
        original_parent,
        original_indent,
        context,
    )

    displayed_contracts = {original.name}

    for variation in variations:
        variation_id = add_variation_row(
            data,
            variation,
            root_id,
            context,
        )

        resulting_contract = next(
            (
                row
                for row in contracts
                if (
                    row.name
                    == variation.custom_resulting_vendor_contract
                )
            ),
            None,
        )

        if (
            resulting_contract
            and resulting_contract.name
            not in displayed_contracts
            and resulting_contract.custom_variation_material_request
            == variation.name
            and variation.docstatus == 1
            and cint(variation.custom_variation_applied)
        ):
            add_vendor_contract_branch(
                data,
                resulting_contract,
                variation_id,
                2,
                context,
            )

            displayed_contracts.add(
                resulting_contract.name
            )

    for contract in contracts:
        if contract.name in displayed_contracts:
            continue

        add_vendor_contract_branch(
            data,
            contract,
            root_id,
            1,
            context,
        )


def add_variation_row(
    data,
    variation,
    root_id,
    context,
):
    variation_no = cint(
        variation.custom_variation_number
    )

    remarks = []

    if variation.custom_variation_reason:
        remarks.append(
            variation.custom_variation_reason
        )

    if (
        variation.custom_previous_start_date
        != variation.custom_revised_start_date
        or variation.custom_previous_end_date
        != variation.custom_revised_end_date
    ):
        remarks.append(
            _("Dates: {0} to {1} revised to {2} to {3}").format(
                variation.custom_previous_start_date or "",
                variation.custom_previous_end_date or "",
                variation.custom_revised_start_date or "",
                variation.custom_revised_end_date or "",
            )
        )

    if variation.custom_resulting_vendor_contract:
        remarks.append(
            _("Resulting Contract: {0}").format(
                variation.custom_resulting_vendor_contract
            )
        )

    if variation.custom_resulting_blanket_order:
        remarks.append(
            _("Resulting Blanket Order: {0}").format(
                variation.custom_resulting_blanket_order
            )
        )

    is_applied = (
        variation.docstatus == 1
        and cint(variation.custom_variation_applied)
    )

    return add_row(
        data=data,
        row_id=f"{root_id}::VAR::{variation.name}",
        parent_id=root_id,
        indent=1,
        transaction=_("Variation {0} - {1}").format(
            variation_no,
            variation.custom_variation_type or "",
        ),
        document_type="Material Request",
        document_reference=variation.name,
        contract_no=context.contract_no,
        transaction_date=variation.transaction_date,
        supplier=context.supplier,
        contract_type=context.contract_type,
        variation_no=variation_no,
        amount=(
            flt(variation.custom_net_variation_value)
            if is_applied
            else None
        ),
        currency=(
            variation.custom_variation_currency
            or context.currency
        ),
        status=get_variation_status(variation),
        remarks=" | ".join(remarks),
    )


def add_vendor_contract_branch(
    data,
    contract,
    parent_id,
    indent,
    context,
):
    currency = (
        contract.custom_contract_currency
        or context.currency
    )

    variation_no = cint(
        contract.custom_variation_number
    )

    vc_id = add_row(
        data=data,
        row_id=f"{parent_id}::VC::{contract.name}",
        parent_id=parent_id,
        indent=indent,
        transaction=(
            _("Revised Vendor Contract")
            if cint(contract.custom_is_variation_contract)
            else _("Original Vendor Contract")
        ),
        document_type="Vendor Contract",
        document_reference=contract.name,
        contract_no=context.contract_no,
        transaction_date=contract.contract_start_date,
        supplier=contract.vendor,
        contract_type=contract.service_type,
        variation_no=variation_no,
        amount=flt(contract.contract_value),
        currency=currency,
        status=get_contract_status(contract),
        remarks=_("Contract Period: {0} to {1}").format(
            contract.contract_start_date or "",
            contract.contract_end_date or "",
        ),
    )

    for bo in context.bo_by_contract.get(
        contract.name,
        [],
    ):
        add_blanket_order_branch(
            data,
            bo,
            vc_id,
            indent + 1,
            context,
            contract.service_type,
            currency,
            variation_no,
        )

    direct_po_items = [
        row
        for row in context.po_items
        if (
            not row.blanket_order
            and row.custom_vendor_contract == contract.name
        )
    ]

    add_purchase_order_branches(
        data=data,
        po_items=direct_po_items,
        parent_id=vc_id,
        indent=indent + 1,
        context=context,
        contract_type=contract.service_type,
        variation_no=variation_no,
    )


def add_blanket_order_branch(
    data,
    bo,
    parent_id,
    indent,
    context,
    contract_type,
    currency,
    variation_no,
):
    items = context.bo_items.get(
        bo.name,
        [],
    )

    blanket_order_amount = get_blanket_order_amount(
        items
    )

    ordered_value = sum(
        flt(row.custom_ordered_value)
        for row in items
    )

    bo_id = add_row(
        data=data,
        row_id=f"{parent_id}::BO::{bo.name}",
        parent_id=parent_id,
        indent=indent,
        transaction=_("Blanket Order"),
        document_type="Blanket Order",
        document_reference=bo.name,
        contract_no=context.contract_no,
        transaction_date=bo.from_date,
        supplier=context.supplier,
        contract_type=contract_type,
        variation_no=variation_no,
        amount=blanket_order_amount,
        currency=currency,
        status=(
            "Superseded"
            if cint(bo.custom_is_superseded)
            else "Submitted"
        ),
        remarks=_(
            "Period: {0} to {1} | Ordered Value: {2}"
        ).format(
            bo.from_date or "",
            bo.to_date or "",
            frappe.format_value(
                ordered_value,
                {
                    "fieldtype": "Currency",
                    "options": currency,
                },
            ),
        ),
    )

    po_items = [
        row
        for row in context.po_items
        if row.blanket_order == bo.name
    ]

    add_purchase_order_branches(
        data=data,
        po_items=po_items,
        parent_id=bo_id,
        indent=indent + 1,
        context=context,
        contract_type=contract_type,
        variation_no=variation_no,
    )


def add_purchase_order_branches(
    data,
    po_items,
    parent_id,
    indent,
    context,
    contract_type,
    variation_no,
):
    grouped = defaultdict(list)

    for row in po_items:
        grouped[row.parent].append(row)

    for po_name, items in grouped.items():
        po = context.purchase_orders.get(po_name)

        if not po:
            continue

        qty, uom = get_qty_and_uom(items)

        po_id = add_row(
            data=data,
            row_id=f"{parent_id}::PO::{po.name}",
            parent_id=parent_id,
            indent=indent,
            transaction=_("Purchase Order"),
            document_type="Purchase Order",
            document_reference=po.name,
            contract_no=context.contract_no,
            transaction_date=po.transaction_date,
            supplier=po.supplier,
            contract_type=contract_type,
            variation_no=variation_no,
            qty=qty,
            uom=uom,
            amount=get_items_amount(items),
            currency=po.currency,
            status=po.status,
        )

        add_purchase_receipt_branches(
            data=data,
            po=po,
            po_items=items,
            parent_id=po_id,
            indent=indent + 1,
            context=context,
            contract_type=contract_type,
            variation_no=variation_no,
        )


def add_purchase_receipt_branches(
    data,
    po,
    po_items,
    parent_id,
    indent,
    context,
    contract_type,
    variation_no,
):
    po_item_names = {
        row.name
        for row in po_items
    }

    receipt_groups = defaultdict(list)

    for row in context.pr_items:
        if row.purchase_order_item in po_item_names:
            receipt_groups[row.parent].append(row)

    displayed_receipt_items = set()

    for pr_name, items in receipt_groups.items():
        pr = context.purchase_receipts.get(pr_name)

        if not pr:
            continue

        qty, uom = get_qty_and_uom(items)

        rejected_qty = sum(
            flt(row.rejected_qty)
            for row in items
        )

        remarks = []

        if cint(pr.is_return):
            remarks.append(
                _("Return Against: {0}").format(
                    pr.return_against or ""
                )
            )

        if rejected_qty and uom:
            remarks.append(
                _("Rejected Quantity: {0} {1}").format(
                    rejected_qty,
                    uom,
                )
            )

        pr_id = add_row(
            data=data,
            row_id=f"{parent_id}::PR::{pr.name}",
            parent_id=parent_id,
            indent=indent,
            transaction=(
                _("Purchase Return")
                if cint(pr.is_return)
                else _("Purchase Receipt")
            ),
            document_type="Purchase Receipt",
            document_reference=pr.name,
            contract_no=context.contract_no,
            transaction_date=pr.posting_date,
            supplier=pr.supplier,
            contract_type=contract_type,
            variation_no=variation_no,
            qty=qty,
            uom=uom,
            amount=get_items_amount(items),
            currency=pr.currency,
            status=pr.status,
            remarks=" | ".join(remarks),
        )

        pr_item_names = {
            row.name
            for row in items
        }

        displayed_receipt_items.update(
            pr_item_names
        )

        invoice_items = [
            row
            for row in context.pi_items
            if row.pr_detail in pr_item_names
        ]

        add_purchase_invoice_branches(
            data=data,
            invoice_items=invoice_items,
            parent_id=pr_id,
            indent=indent + 1,
            context=context,
            contract_type=contract_type,
            variation_no=variation_no,
        )

    direct_invoice_items = [
        row
        for row in context.pi_items
        if (
            row.po_detail in po_item_names
            and not row.pr_detail
        )
    ]

    add_purchase_invoice_branches(
        data=data,
        invoice_items=direct_invoice_items,
        parent_id=parent_id,
        indent=indent,
        context=context,
        contract_type=contract_type,
        variation_no=variation_no,
    )


def add_purchase_invoice_branches(
    data,
    invoice_items,
    parent_id,
    indent,
    context,
    contract_type,
    variation_no,
):
    grouped = defaultdict(list)

    for row in invoice_items:
        grouped[row.parent].append(row)

    for pi_name, items in grouped.items():
        pi = context.purchase_invoices.get(pi_name)

        if not pi:
            continue

        qty, uom = get_qty_and_uom(items)

        add_row(
            data=data,
            row_id=f"{parent_id}::PI::{pi.name}",
            parent_id=parent_id,
            indent=indent,
            transaction=(
                _("Purchase Credit Note")
                if cint(pi.is_return)
                else _("Purchase Invoice")
            ),
            document_type="Purchase Invoice",
            document_reference=pi.name,
            contract_no=context.contract_no,
            transaction_date=pi.posting_date,
            supplier=pi.supplier,
            contract_type=contract_type,
            variation_no=variation_no,
            qty=qty,
            uom=uom,
            amount=get_items_amount(items),
            currency=pi.currency,
            status=pi.status,
            remarks=(
                _("Return Against: {0}").format(
                    pi.return_against or ""
                )
                if cint(pi.is_return)
                else None
            ),
        )