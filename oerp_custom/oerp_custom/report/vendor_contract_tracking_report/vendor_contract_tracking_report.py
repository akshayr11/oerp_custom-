
from collections import Counter, defaultdict

import frappe
from frappe import _
from frappe.utils import cint, getdate


def execute(filters=None):
    filters = frappe._dict(filters or {})

    if not filters.get("company"):
        frappe.throw(_("Company is required."))

    if filters.get("from_date") and filters.get("to_date"):
        if getdate(filters.from_date) > getdate(filters.to_date):
            frappe.throw(_("From Date cannot be after To Date."))

    data = get_data(filters)
    columns = get_columns()

    return columns, data, None, None, None, True


def get_columns_old():
    def col(label, fieldname, fieldtype="Data", width=130, options=None):
        result = dict(
            label=_(label),
            fieldname=fieldname,
            fieldtype=fieldtype,
            width=width
        )

        if options:
            result["options"] = options

        return result

    def money(label, fieldname, currency):
        return col(label, fieldname, "Currency", 125, currency)

    return [
        col("Active PR", "material_request", "Link", 185, "Material Request"),
        col("Active Contract", "vendor_contract", "Link", 200, "Vendor Contract"),
        col("Contract No", "contract_no", width=160),
        col("Supplier", "supplier", "Link", 165, "Supplier"),
        col("Item", "item_code", "Link", 155, "Item"),
        col("Item Name", "item_name", width=210),
        col("Contract Line", "contract_line", width=125),
        col("Reg No", "reg_no", width=115),
        col("Contract UOM", "contract_uom", "Link", 105, "UOM"),
        col("Contract Qty", "contract_qty", "Float", 115),
        money("Contract Rate", "contract_rate", "contract_currency"),
        col("Contract VAT", "contract_vat", width=145),
        col("Contract Currency", "contract_currency", "Link", 105, "Currency"),
        col("Active Blanket Order", "blanket_order", "Link", 185, "Blanket Order"),
        col("PO Blanket Order", "source_blanket_order", "Link", 185, "Blanket Order"),
        col("PO", "purchase_order", "Link", 200, "Purchase Order"),
        col("PO Item Qty", "po_qty", "Float", 115),
        col("PO UOM", "po_uom", "Link", 100, "UOM"),
        money("PO Rate", "po_rate", "po_currency"),
        col("PO VAT", "po_vat", width=145),
        money("Net Amount", "po_net_amount", "po_currency"),
        col("PO Currency", "po_currency", "Link", 100, "Currency"),
        col("GRV No", "purchase_receipt", "Link", 180, "Purchase Receipt"),
        col("Received Qty", "received_qty", "Float", 115),
        col("GRV UOM", "receipt_uom", "Link", 100, "UOM"),
        money("Received Rate", "receipt_rate", "receipt_currency"),
        col("Received Warehouse", "warehouse", "Link", 180, "Warehouse"),
        col("GRV Currency", "receipt_currency", "Link", 100, "Currency"),
        col("Purchase Invoice No", "purchase_invoice", "Link", 200, "Purchase Invoice"),
        col("Invoice Qty", "invoice_qty", "Float", 115),
        col("Invoice UOM", "invoice_uom", "Link", 100, "UOM"),
        money("Invoice Rate", "invoice_rate", "invoice_currency"),
        col("VAT Code", "invoice_vat_code", width=130),
        money("Net Invoiced Amount", "invoice_net_amount", "invoice_currency"),
        col("Invoice Currency", "invoice_currency", "Link", 105, "Currency"),
        col("Tracking Note", "tracking_note", width=260),
    ]


def get_columns():
    return [
        {
            "label": _("Active PR"),
            "fieldname": "material_request",
            "fieldtype": "Link",
            "options": "Material Request",
            "width": 185
        },
        {
            "label": _("Active Contract"),
            "fieldname": "vendor_contract",
            "fieldtype": "Link",
            "options": "Vendor Contract",
            "width": 200
        },
        {
            "label": _("Contract No"),
            "fieldname": "contract_no",
            "fieldtype": "Data",
            "width": 160
        },
        {
            "label": _("Supplier"),
            "fieldname": "supplier",
            "fieldtype": "Link",
            "options": "Supplier",
            "width": 165
        },
        {
            "label": _("Item Code"),
            "fieldname": "item_code",
            "fieldtype": "Link",
            "options": "Item",
            "width": 155
        },
        {
            "label": _("Item Name"),
            "fieldname": "item_name",
            "fieldtype": "Data",
            "width": 210
        },
        {
            "label": _("Contract Line"),
            "fieldname": "contract_line",
            "fieldtype": "Data",
            "width": 125
        },
        {
            "label": _("Reg No"),
            "fieldname": "reg_no",
            "fieldtype": "Data",
            "width": 115
        },
        {
            "label": _("Contract UOM"),
            "fieldname": "contract_uom",
            "fieldtype": "Link",
            "options": "UOM",
            "width": 105
        },
        {
            "label": _("Contract Qty"),
            "fieldname": "contract_qty",
            "fieldtype": "Float",
            "width": 115
        },
        {
            "label": _("Contract Rate"),
            "fieldname": "contract_rate",
            "fieldtype": "Currency",
            "options": "contract_currency",
            "width": 125
        },
        {
            "label": _("Contract VAT"),
            "fieldname": "contract_vat",
            "fieldtype": "Data",
            "width": 145
        },
        {
            "label": _("Contract Currency"),
            "fieldname": "contract_currency",
            "fieldtype": "Link",
            "options": "Currency",
            "width": 105
        },
        {
            "label": _("Active Blanket Order"),
            "fieldname": "blanket_order",
            "fieldtype": "Link",
            "options": "Blanket Order",
            "width": 185
        },
        {
            "label": _("PO Blanket Order"),
            "fieldname": "source_blanket_order",
            "fieldtype": "Link",
            "options": "Blanket Order",
            "width": 185
        },
        {
            "label": _("PO"),
            "fieldname": "purchase_order",
            "fieldtype": "Link",
            "options": "Purchase Order",
            "width": 200
        },
        {
            "label": _("PO Item Qty"),
            "fieldname": "po_qty",
            "fieldtype": "Float",
            "width": 115
        },
        {
            "label": _("PO UOM"),
            "fieldname": "po_uom",
            "fieldtype": "Link",
            "options": "UOM",
            "width": 100
        },
        {
            "label": _("PO Rate"),
            "fieldname": "po_rate",
            "fieldtype": "Currency",
            "options": "po_currency",
            "width": 125
        },
        {
            "label": _("PO VAT"),
            "fieldname": "po_vat",
            "fieldtype": "Data",
            "width": 145
        },
        {
            "label": _("Net Amount"),
            "fieldname": "po_net_amount",
            "fieldtype": "Currency",
            "options": "po_currency",
            "width": 125
        },
        {
            "label": _("PO Currency"),
            "fieldname": "po_currency",
            "fieldtype": "Link",
            "options": "Currency",
            "width": 100
        },
        {
            "label": _("GRV No"),
            "fieldname": "purchase_receipt",
            "fieldtype": "Link",
            "options": "Purchase Receipt",
            "width": 180
        },
        {
            "label": _("Received Qty"),
            "fieldname": "received_qty",
            "fieldtype": "Float",
            "width": 115
        },
        {
            "label": _("GRV UOM"),
            "fieldname": "receipt_uom",
            "fieldtype": "Link",
            "options": "UOM",
            "width": 100
        },
        {
            "label": _("Received Rate"),
            "fieldname": "receipt_rate",
            "fieldtype": "Currency",
            "options": "receipt_currency",
            "width": 125
        },
        {
            "label": _("Received Warehouse"),
            "fieldname": "warehouse",
            "fieldtype": "Link",
            "options": "Warehouse",
            "width": 180
        },
        {
            "label": _("GRV Currency"),
            "fieldname": "receipt_currency",
            "fieldtype": "Link",
            "options": "Currency",
            "width": 100
        },
        {
            "label": _("Purchase Invoice No"),
            "fieldname": "purchase_invoice",
            "fieldtype": "Link",
            "options": "Purchase Invoice",
            "width": 200
        },
        {
            "label": _("Invoice Qty"),
            "fieldname": "invoice_qty",
            "fieldtype": "Float",
            "width": 115
        },
        {
            "label": _("Invoice UOM"),
            "fieldname": "invoice_uom",
            "fieldtype": "Link",
            "options": "UOM",
            "width": 100
        },
        {
            "label": _("Invoice Rate"),
            "fieldname": "invoice_rate",
            "fieldtype": "Currency",
            "options": "invoice_currency",
            "width": 125
        },
        {
            "label": _("VAT Code"),
            "fieldname": "invoice_vat_code",
            "fieldtype": "Data",
            "width": 130
        },
        {
            "label": _("Net Invoiced Amount"),
            "fieldname": "invoice_net_amount",
            "fieldtype": "Currency",
            "options": "invoice_currency",
            "width": 125
        },
        {
            "label": _("Invoice Currency"),
            "fieldname": "invoice_currency",
            "fieldtype": "Link",
            "options": "Currency",
            "width": 105
        },
        {
            "label": _("Tracking Note"),
            "fieldname": "tracking_note",
            "fieldtype": "Data",
            "width": 260
        }
    ]


def fields_for(doctype, fields):
    valid = set(frappe.get_meta(doctype).get_valid_columns())

    return [field for field in fields if field in valid]


def parents(doctype, filters, fields):
    if not frappe.has_permission(doctype, "read"):
        return []

    return frappe.get_list(
        doctype,
        filters=filters,
        fields=fields_for(doctype, fields),
        order_by="creation asc, name asc",
        limit_page_length=0
    )


def children(doctype, parenttype, parent_names, fields):
    names = sorted(set(parent_names))

    if not names:
        return []

    return frappe.get_all(
        doctype,
        filters={
            "parent": ["in", names],
            "parenttype": parenttype
        },
        fields=fields_for(doctype, fields),
        order_by="parent asc, idx asc, name asc"
    )


def group_by(rows, field):
    result = defaultdict(list)

    for row in rows:
        result[row.get(field)].append(row)

    return result


def lookup_children(
    doctype,
    parenttype,
    parent_filters,
    link_filters,
    header_fields,
    item_fields
):
    candidate_parents = set()

    if not frappe.has_permission(parenttype, "read"):
        return {}, []

    for field, values in link_filters:
        values = sorted(set(v for v in values if v))

        if not values or field not in fields_for(doctype, [field]):
            continue

        candidate_parents.update(
            frappe.get_all(
                doctype,
                filters={
                    "parenttype": parenttype,
                    field: ["in", values]
                },
                pluck="parent",
                distinct=True
            )
        )

    if not candidate_parents:
        return {}, []

    headers = parents(
        parenttype,
        {
            **parent_filters,
            "name": ["in", sorted(candidate_parents)]
        },
        header_fields
    )

    header_map = {
        row.name: row
        for row in headers
    }

    rows = children(
        doctype,
        parenttype,
        header_map,
        item_fields
    )

    link_sets = [
        (field, set(values))
        for field, values in link_filters
    ]

    return header_map, [
        row for row in rows
        if any(
            row.get(field) in values
            for field, values in link_sets
        )
    ]


def vat_label(row):
    code = row.get("vat_code")

    template = (
        row.get("item_tax_template")
        or row.get("custom_item_tax_template")
    )

    percentage = row.get("vat_percentage")

    name = code or template

    if percentage is not None and (code or percentage):
        if name:
            return f"{name} ({float(percentage):g}%)"

        return f"{float(percentage):g}%"

    return name or ""


def contract_vat(contract, row):
    if contract.get("vat_applicable") in (0, "0", "No"):
        return _("Not Applicable")

    return vat_label(row)


def revision_key(doc):
    return (
        cint(doc.get("custom_variation_number")),
        str(doc.get("creation") or ""),
        doc.name
    )


def select_chains(contracts, filters):
    chains = defaultdict(list)

    for contract in contracts:
        root = (
            contract.get("custom_original_vendor_contract")
            or contract.name
        )

        chains[root].append(contract)

    for root, chain in chains.items():

        by_name = {
            row.name: row
            for row in chain
        }

        original = by_name.get(root)

        if not original:
            continue

        if (
            filters.get("vendor_contract")
            and filters.vendor_contract not in by_name
        ):
            continue

        start = original.get("contract_start_date")

        if filters.get("from_date"):
            if not start or getdate(start) < getdate(filters.from_date):
                continue

        if filters.get("to_date"):
            if not start or getdate(start) > getdate(filters.to_date):
                continue

        active = [
            row for row in chain
            if row.get("custom_contract_status") != "Superseded"
            and not row.get("custom_superseded_by")
        ]

        if active:
            yield root, chain, max(active, key=revision_key)


def unique_item(
    rows,
    item,
    item_field,
    reg=None,
    reg_field=None
):
    matches = [
        row for row in rows
        if row.get(item_field) == item
    ]

    if len(matches) > 1 and reg and reg_field:
        matches = [
            row for row in matches
            if row.get(reg_field) == reg
        ]

    return matches[0] if len(matches) == 1 else None


def contract_lineage(chain, vc_items):
    by_row = {}
    by_contract = {}

    pending = sorted(chain, key=revision_key)

    for contract in pending:

        prior = by_contract.get(
            contract.get("custom_previous_vendor_contract"),
            {}
        )

        prior_rows = vc_items.get(
            contract.get("custom_previous_vendor_contract"),
            []
        )

        row_keys = {}

        for row in vc_items.get(contract.name, []):

            key = (
                row.get("custom_contract_line_id")
                if contract.get("custom_is_variation_contract")
                else None
            )

            if not key:

                if contract.get("custom_previous_vendor_contract"):

                    match = unique_item(
                        prior_rows,
                        row.item,
                        "item",
                        row.get("reg_no"),
                        "reg_no"
                    )

                    key = prior.get(match.name) if match else None

                key = key or row.name

            row_keys[row.name] = key
            by_row[row.name] = key

        by_contract[contract.name] = row_keys

    return by_row


def map_bo_lines(
    bo,
    items,
    vc_items,
    line_by_vc_row
):
    contract_rows = vc_items.get(
        bo.custom_vendor_contract,
        []
    )

    by_name = {
        row.name: row
        for row in contract_rows
    }

    result = {}

    for row in items:

        ref = row.get("custom_vendor_contract_item")

        match = by_name.get(ref) if ref else unique_item(
            contract_rows,
            row.item_code,
            "item",
            row.get("custom_reg_no"),
            "reg_no"
        )

        if match and match.item == row.item_code:

            result[row.name] = line_by_vc_row.get(
                match.name
            )

    return result


def po_line_key(
    row,
    bo_map,
    bo_items,
    vc_items,
    line_by_vc,
    line_by_bo
):
    bo_name = row.get("blanket_order")

    if bo_name:

        if bo_name not in bo_map:
            return None

        candidates = bo_items.get(bo_name, [])

        ref = (
            row.get("custom_blanket_order_item")
            or row.get("blanket_order_item")
        )

        if ref:
            match = next(
                (r for r in candidates if r.name == ref),
                None
            )

        else:
            match = unique_item(
                candidates,
                row.item_code,
                "item_code",
                row.get("custom_reg_no"),
                "custom_reg_no"
            )

        if match and match.item_code == row.item_code:
            return line_by_bo.get(match.name)

        return None

    match = unique_item(
        vc_items.get(row.get("custom_vendor_contract"), []),
        row.item_code,
        "item",
        row.get("custom_reg_no"),
        "reg_no"
    )

    return line_by_vc.get(match.name) if match else None


def related_documents(company, contract_names, bo_names):

    header_fields = [
        "name",
        "currency",
        "company",
        "supplier",
        "creation"
    ]

    money_fields = [
        "qty",
        "uom",
        "rate",
        "net_amount",
        "vat_code",
        "vat_percentage",
        "item_tax_template"
    ]

    row_fields = [
        "name",
        "parent",
        "idx",
        "item_code",
        "item_name"
    ] + money_fields

    filters = {
        "company": company,
        "docstatus": 1
    }

    po_headers, po_rows = lookup_children(
        "Purchase Order Item",
        "Purchase Order",
        filters,
        [
            ("blanket_order", bo_names),
            ("custom_vendor_contract", contract_names)
        ],
        header_fields,
        row_fields + [
            "blanket_order",
            "custom_vendor_contract",
            "custom_blanket_order_item",
            "blanket_order_item",
            "custom_reg_no"
        ]
    )

    po_names = set(row.name for row in po_rows)

    grv_headers, grv_rows = lookup_children(
        "Purchase Receipt Item",
        "Purchase Receipt",
        filters,
        [
            ("purchase_order_item", po_names)
        ],
        header_fields,
        row_fields + [
            "purchase_order_item",
            "purchase_order",
            "received_qty",
            "warehouse"
        ]
    )

    grv_names = set(row.name for row in grv_rows)

    pi_headers, pi_rows = lookup_children(
        "Purchase Invoice Item",
        "Purchase Invoice",
        filters,
        [
            ("po_detail", po_names),
            ("pr_detail", grv_names)
        ],
        header_fields,
        row_fields + [
            "po_detail",
            "pr_detail",
            "purchase_order",
            "purchase_receipt"
        ]
    )

    return (
        po_headers,
        po_rows,
        grv_headers,
        grv_rows,
        pi_headers,
        pi_rows
    )


def get_data(filters):

    company = filters.company

    vc_filters = {
        "company": company,
        "docstatus": 1
    }

    if filters.get("supplier"):
        vc_filters["vendor"] = filters.supplier

    vc_fields = [
        "name",
        "company",
        "vendor",
        "contract_no",
        "contract_start_date",
        "contract_end_date",
        "material_request",
        "custom_variation_material_request",
        "custom_original_vendor_contract",
        "custom_previous_vendor_contract",
        "custom_contract_status",
        "custom_superseded_by",
        "custom_is_variation_contract",
        "custom_variation_number",
        "custom_contract_currency",
        "currency",
        "vat_applicable",
        "creation"
    ]

    contracts = parents(
        "Vendor Contract",
        vc_filters,
        vc_fields
    )

    chains = list(
        select_chains(contracts, filters)
    )

    contract_names = {
        row.name
        for _, chain, _ in chains
        for row in chain
    }

    if not contract_names:
        return []

    vc_items = group_by(
        children(
            "Vendor Contract Items Table",
            "Vendor Contract",
            contract_names,
            [
                "name",
                "parent",
                "idx",
                "item",
                "item_name",
                "uom",
                "qty",
                "rate",
                "currency",
                "item_tax_template",
                "vat_code",
                "vat_percentage",
                "reg_no",
                "custom_contract_line_id"
            ]
        ),
        "parent"
    )

    bos = parents(
        "Blanket Order",
        {
            "company": company,
            "docstatus": 1,
            "blanket_order_type": "Purchasing",
            "custom_vendor_contract": [
                "in",
                sorted(contract_names)
            ]
        },
        [
            "name",
            "custom_vendor_contract",
            "custom_is_superseded",
            "custom_superseded_by",
            "creation"
        ]
    )

    bo_map = {
        row.name: row
        for row in bos
    }

    bo_items = group_by(
        children(
            "Blanket Order Item",
            "Blanket Order",
            bo_map,
            [
                "name",
                "parent",
                "idx",
                "item_code",
                "custom_vendor_contract_item",
                "custom_reg_no"
            ]
        ),
        "parent"
    )

    bo_by_contract = group_by(
        bos,
        "custom_vendor_contract"
    )

    (
        po_headers,
        po_rows,
        grv_headers,
        grv_rows,
        pi_headers,
        pi_rows
    ) = related_documents(
        company,
        contract_names,
        set(bo_map)
    )

    grv_by_po = group_by(
        grv_rows,
        "purchase_order_item"
    )

    grv_by_name = {
        row.name: row
        for row in grv_rows
    }

    po_by_name = {
        row.name: row
        for row in po_rows
    }

    pi_by_grv = defaultdict(list)
    pi_by_po = defaultdict(list)

    for row in pi_rows:

        grv = grv_by_name.get(
            row.get("pr_detail")
        )

        if grv:

            if (
                row.get("po_detail")
                and row.po_detail != grv.purchase_order_item
            ):

                row["tracking_note"] = _(
                    "Invoice PO and GRV references disagree; "
                    "verify source links."
                )

                target = (
                    row.po_detail
                    if row.po_detail in po_by_name
                    else grv.purchase_order_item
                )

                pi_by_po[target].append(row)

                continue

            pi_by_grv[grv.name].append(row)

        elif (
            not row.get("pr_detail")
            and row.get("po_detail") in po_by_name
        ):

            pi_by_po[row.po_detail].append(row)

        elif row.get("po_detail") in po_by_name:

            row["tracking_note"] = _(
                "Invoice references a GRV outside "
                "the visible submitted receipts."
            )

            pi_by_po[row.po_detail].append(row)

    base_mrs = {
        row.get("material_request")
        for _, _, row in chains
    } | {
        row.get("custom_variation_material_request")
        for _, _, row in chains
    }

    visible_mrs = set()

    if any(base_mrs):

        visible_mrs = {
            row.name
            for row in parents(
                "Material Request",
                {
                    "company": company,
                    "docstatus": 1,
                    "name": [
                        "in",
                        sorted(value for value in base_mrs if value)
                    ]
                },
                ["name"]
            )
        }

    latest_mr = {}

    if all(
        fields_for("Material Request", [field])
        for field in (
            "custom_original_vendor_contract",
            "custom_variation_applied",
            "custom_variation_number"
        )
    ):

        applied = parents(
            "Material Request",
            {
                "company": company,
                "docstatus": 1,
                "custom_variation_applied": 1,
                "custom_original_vendor_contract": [
                    "in",
                    sorted(root for root, _, _ in chains)
                ]
            },
            [
                "name",
                "custom_original_vendor_contract",
                "custom_variation_number",
                "creation"
            ]
        )

        for mr in sorted(applied, key=revision_key):

            latest_mr[
                mr.custom_original_vendor_contract
            ] = mr.name

    po_by_contract = defaultdict(list)

    for po in po_rows:

        source_bo = bo_map.get(
            po.get("blanket_order")
        )

        contract_name = (
            source_bo.custom_vendor_contract
            if source_bo
            else po.get("custom_vendor_contract")
        )

        if contract_name in contract_names:
            po_by_contract[contract_name].append(po)

    data = []

    for root, chain, active in chains:

        line_by_vc = contract_lineage(
            chain,
            vc_items
        )

        chain_bos = [
            bo
            for contract in chain
            for bo in bo_by_contract.get(contract.name, [])
        ]

        line_by_bo = {}

        for bo in chain_bos:

            line_by_bo.update(
                map_bo_lines(
                    bo,
                    bo_items.get(bo.name, []),
                    vc_items,
                    line_by_vc
                )
            )

        active_bos = [
            bo
            for bo in bo_by_contract.get(active.name, [])
            if not cint(bo.get("custom_is_superseded"))
            and not bo.get("custom_superseded_by")
        ]

        active_bo = (
            active_bos[0].name
            if len(active_bos) == 1
            else None
        )

        active_mr = latest_mr.get(root)

        if not active_mr:

            candidate = (
                active.get("custom_variation_material_request")
                or active.get("material_request")
            )

            active_mr = (
                candidate
                if candidate in visible_mrs
                else None
            )

        common = dict(
            material_request=active_mr,
            vendor_contract=active.name,
            contract_no=active.contract_no,
            supplier=active.vendor,
            blanket_order=active_bo
        )

        if len(active_bos) > 1:

            common["tracking_note"] = _(
                "Multiple active Blanket Orders; "
                "reconcile the contract chain."
            )

        line_pos = defaultdict(list)

        for contract in chain:

            for po in po_by_contract.get(contract.name, []):

                key = po_line_key(
                    po,
                    bo_map,
                    bo_items,
                    vc_items,
                    line_by_vc,
                    line_by_bo
                )

                line_pos[key].append(po)

        active_items = vc_items.get(active.name, [])

        key_counts = Counter(
            line_by_vc.get(item.name)
            for item in active_items
        )

        for item in active_items:

            key = line_by_vc.get(item.name)

            pos = (
                line_pos.pop(key, [])
                if key and key_counts[key] == 1
                else []
            )

            base = {
                **common,
                "item_code": item.item,
                "item_name": item.get("item_name"),
                "reg_no": item.get("reg_no"),
                "contract_line": item.idx,
                "contract_uom": item.get("uom"),
                "contract_rate": item.get("rate"),
                "contract_vat": contract_vat(active, item),
                "contract_currency": (
                    item.get("currency")
                    or active.get("custom_contract_currency")
                    or active.get("currency")
                )
            }

            if key_counts[key] > 1:

                base["tracking_note"] = _(
                    "Duplicate active contract line identity; "
                    "verify source links."
                )

            first = len(data)

            for po in pos:

                data.extend(
                    expand_po(
                        base,
                        po,
                        po_headers,
                        grv_by_po,
                        grv_headers,
                        pi_by_grv,
                        pi_by_po,
                        pi_headers
                    )
                )

            if len(data) == first:
                data.append(dict(base))

            data[first]["contract_qty"] = item.get("qty")

        for key, pos in line_pos.items():

            for po in pos:

                base = {
                    **common,
                    "item_code": po.item_code,
                    "item_name": po.get("item_name"),
                    "reg_no": po.get("custom_reg_no"),
                    "tracking_note": _(
                        "No unique active contract line; "
                        "check source row links."
                    )
                }

                data.extend(
                    expand_po(
                        base,
                        po,
                        po_headers,
                        grv_by_po,
                        grv_headers,
                        pi_by_grv,
                        pi_by_po,
                        pi_headers
                    )
                )

    return data


def expand_po(
    base,
    po,
    po_headers,
    grv_by_po,
    grv_headers,
    pi_by_grv,
    pi_by_po,
    pi_headers
):

    base = {
        **base,
        "purchase_order": po.parent,
        "source_blanket_order": po.get("blanket_order"),
        "po_currency": po_headers[po.parent].get("currency"),
        "po_uom": po.get("uom"),
        "po_rate": po.get("rate"),
        "po_vat": vat_label(po)
    }

    result = []

    for grv in grv_by_po.get(po.name, []):

        receipt = {
            **base,
            "purchase_receipt": grv.parent,
            "receipt_currency": grv_headers[grv.parent].get(
                "currency"
            ),
            "receipt_uom": grv.get("uom"),
            "warehouse": grv.get("warehouse"),
            "receipt_rate": grv.get("rate")
        }

        invoices = pi_by_grv.get(grv.name, [])

        start = len(result)

        if invoices:

            result.extend(
                invoice_row(receipt, invoice, pi_headers)
                for invoice in invoices
            )

        else:

            result.append(dict(receipt))

        result[start]["received_qty"] = (
            grv.get("received_qty")
            if grv.get("received_qty") is not None
            else grv.qty
        )

    for invoice in pi_by_po.get(po.name, []):

        result.append(
            invoice_row(base, invoice, pi_headers)
        )

    if not result:

        result.append(dict(base))

    result[0].update(
        po_qty=po.get("qty"),
        po_net_amount=po.get("net_amount")
    )

    return result


def invoice_row(base, row, headers):

    result = {
        **base,
        "purchase_invoice": row.parent,
        "invoice_qty": row.get("qty"),
        "invoice_uom": row.get("uom"),
        "invoice_rate": row.get("rate"),
        "invoice_vat_code": row.get("vat_code"),
        "invoice_net_amount": row.get("net_amount"),
        "invoice_currency": headers[row.parent].get("currency")
    }

    if row.get("tracking_note"):

        result["tracking_note"] = " / ".join(
            filter(
                None,
                [
                    base.get("tracking_note"),
                    row.tracking_note
                ]
            )
        )

    return result