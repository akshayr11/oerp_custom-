"""Choose one procurement route per submitted SQ Comparison."""

import frappe
from frappe import _
from frappe.utils import cint, flt

EPS = 1e-8


def comparison_names(supplier_quotation=None, supplier_quotation_item=None, material_request=None):
	if not supplier_quotation and not supplier_quotation_item:
		return []

	conditions = []
	values = []
	for fieldname, value in (
		("supplier_quotation", supplier_quotation),
		("supplier_quotation_item", supplier_quotation_item),
		("material_request", material_request),
	):
		if value:
			conditions.append(f"a.{fieldname} = %s")
			values.append(value)

	return frappe.db.sql(
		"""
		SELECT DISTINCT c.name
		FROM `tabSQ Comparison` c
		JOIN `tabSQ Comparison Items` a ON a.parent = c.name
		WHERE c.docstatus = 1 AND a.docstatus = 1
			AND a.parenttype = 'SQ Comparison'
			AND """
		+ " AND ".join(conditions),
		tuple(values),
		pluck=True,
	)


def lock_comparisons(names):
	for name in sorted(set(names)):
		if not frappe.db.sql(
			"SELECT name FROM `tabSQ Comparison` WHERE name = %s AND docstatus = 1 FOR UPDATE",
			(name,),
		):
			frappe.throw(_("SQ Comparison {0} must be submitted.").format(name))


def linked_documents(name, lock=False):
	"""Find links through the exact approved SQ child references, not item codes."""
	suffix = " FOR UPDATE" if lock else ""
	purchase_orders = frappe.db.sql(
		"""
		SELECT p.name
		FROM `tabSQ Comparison Items` a
		JOIN `tabPurchase Order Item` i
			ON i.supplier_quotation_item = a.supplier_quotation_item
			OR (
				COALESCE(i.supplier_quotation_item, '') = ''
				AND i.supplier_quotation = a.supplier_quotation
				AND COALESCE(i.material_request_item, '') != ''
				AND i.material_request_item = a.material_request_item
			)
		JOIN `tabPurchase Order` p ON p.name = i.parent
		WHERE a.parent = %s AND a.parenttype = 'SQ Comparison'
			AND a.docstatus = 1 AND COALESCE(a.supplier_quotation_item, '') != ''
			AND p.docstatus < 2
			AND COALESCE(i.blanket_order, '') = ''
		""" + suffix,
		(name,),
		pluck=True,
	)
	vendor_contracts = frappe.db.sql(
		"""
		SELECT vc.name
		FROM `tabSQ Comparison Items` a
		JOIN `tabVendor Contract Items Table` i
			ON i.custom_supplier_quotation_item = a.supplier_quotation_item
		JOIN `tabVendor Contract` vc ON vc.name = i.parent
			AND vc.custom_supplier_quotation = a.supplier_quotation
		WHERE a.parent = %s AND a.parenttype = 'SQ Comparison'
			AND a.docstatus = 1 AND COALESCE(a.supplier_quotation_item, '') != ''
			AND vc.docstatus < 2
			AND COALESCE(vc.custom_is_variation_contract, 0) = 0
		""" + suffix,
		(name,),
		pluck=True,
	)
	return frappe._dict(
		purchase_orders=sorted(set(purchase_orders)),
		vendor_contracts=sorted(set(vendor_contracts)),
	)


def validate_route(names, route):
	"""Serialize the route decision before any new PO or contract is saved."""
	names = sorted(set(names))
	lock_comparisons(names)
	for name in names:
		links = linked_documents(name, lock=True)
		opposite = links.vendor_contracts if route == "Purchase Order" else links.purchase_orders
		if opposite:
			frappe.throw(
				_("SQ Comparison {0} already has a {1}. You cannot create a {2} from it.").format(
					name,
					_("Vendor Contract") if route == "Purchase Order" else _("Purchase Order"),
					_(route),
				)
			)


def approved_po_rows(comparison, supplier_quotation):
	"""Select the exact approved quotation rows in this comparison."""
	if comparison.docstatus != 1:
		frappe.throw(_("SQ Comparison must be submitted."))

	rfq = frappe.get_doc("Request for Quotation", comparison.request_for_quotation)
	rfq.check_permission("read")
	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	sq.check_permission("read")
	if rfq.docstatus != 1 or sq.docstatus != 1 or sq.company != rfq.company:
		frappe.throw(_("Use a submitted Supplier Quotation for the same company."))

	selected = {
		row.supplier_quotation_item
		for row in comparison.approved_suppliers
		if row.supplier_quotation == sq.name and row.approved_supplier == sq.supplier
	}
	items = {row.name: row for row in sq.items}
	if not selected or not selected.issubset(items):
		frappe.throw(_("No valid quotation items match the selected supplier."))

	result = [
		item for item in sq.items
		if item.name in selected and cint(item.get("quote_approval1"))
	]
	if not result:
		frappe.throw(_("No approved Supplier Quotation items are available."))
	for item in result:
		if item.get("request_for_quotation") not in (None, "", rfq.name):
			frappe.throw(_("Quotation item {0} belongs to another RFQ.").format(item.name))
	return sq, result


def po_options(comparison):
	rows = frappe.db.sql(
		"""
		SELECT sq.name AS supplier_quotation, sq.supplier, i.name AS item_name, i.qty, i.conversion_factor
		FROM `tabSQ Comparison Items` a
		JOIN `tabSupplier Quotation Item` i
			ON i.name = a.supplier_quotation_item AND i.parent = a.supplier_quotation
		JOIN `tabSupplier Quotation` sq ON sq.name = i.parent
		WHERE a.parent = %s AND a.docstatus = 1
			AND a.parenttype = 'SQ Comparison'
			AND sq.docstatus = 1 AND i.quote_approval1 = 1
			AND sq.supplier = a.approved_supplier AND sq.company = %s
		ORDER BY sq.supplier, sq.name
		""",
		(comparison.name, frappe.db.get_value("Request for Quotation", comparison.request_for_quotation, "company")),
		as_dict=True,
	)
	ordered = ordered_quantities([row.item_name for row in rows])
	options = {}
	for row in rows:
		if flt(row.qty) * flt(row.conversion_factor) - ordered[row.item_name] <= EPS:
			continue
		if frappe.has_permission("Supplier Quotation", "read", row.supplier_quotation):
			options[row.supplier_quotation] = {
				"supplier": row.supplier,
				"supplier_quotation": row.supplier_quotation,
			}
	return list(options.values())


def has_remaining_contract_awards(name):
	return bool(frappe.db.sql(
		"""
		SELECT a.name
		FROM `tabSQ Comparison Items` a
		JOIN `tabSupplier Quotation Item` i
			ON i.name = a.supplier_quotation_item AND i.parent = a.supplier_quotation
		JOIN `tabSupplier Quotation` sq ON sq.name = i.parent
		WHERE a.parent = %s AND a.docstatus = 1 AND i.quote_approval1 = 1
			AND sq.docstatus = 1 AND sq.supplier = a.approved_supplier
			AND NOT EXISTS (
				SELECT 1 FROM `tabVendor Contract` vc
				JOIN `tabVendor Contract Items Table` vci ON vci.parent = vc.name
				WHERE vc.docstatus < 2
					AND COALESCE(vc.custom_is_variation_contract, 0) = 0
					AND vc.custom_supplier_quotation = a.supplier_quotation
					AND vci.custom_supplier_quotation_item = a.supplier_quotation_item
			)
		LIMIT 1
		""",
		(name,),
	))


@frappe.whitelist()
def get_comparison_actions(source_name):
	comparison = frappe.get_doc("SQ Comparison", source_name)
	comparison.check_permission("read")
	if comparison.docstatus != 1:
		return None

	links = linked_documents(source_name)
	return {
		"can_create_purchase_order": not links.vendor_contracts and frappe.has_permission("Purchase Order", "create"),
		"can_create_vendor_contract": (
			not links.purchase_orders
			and frappe.has_permission("Vendor Contract", "create")
			and has_remaining_contract_awards(source_name)
		),
		"purchase_orders": [
			name for name in links.purchase_orders
			if frappe.has_permission("Purchase Order", "read", name)
		],
		"vendor_contracts": [
			name for name in links.vendor_contracts
			if frappe.has_permission("Vendor Contract", "read", name)
		],
		"po_options": po_options(comparison) if not links.vendor_contracts else [],
	}


def ordered_quantities(names, exclude=None, lock=False):
	"""Count all non-cancelled PO quantities, including drafts, by SQ child row."""
	from collections import defaultdict

	totals = defaultdict(float)
	if not names:
		return totals
	rows = frappe.db.sql(
		"""
		SELECT i.supplier_quotation_item, i.qty, i.conversion_factor
		FROM `tabPurchase Order Item` i
		JOIN `tabPurchase Order` p ON p.name = i.parent
		WHERE p.docstatus < 2 AND i.supplier_quotation_item IN %s AND p.name != %s
		""" + (" FOR UPDATE" if lock else ""),
		(tuple(sorted(set(names))), exclude or ""),
		as_dict=True,
	)
	for row in rows:
		totals[row.supplier_quotation_item] += flt(row.qty) * flt(row.conversion_factor)
	return totals


def make_comparison_po(source_name, supplier_quotation, target_doc=None, items_only=False):
	"""Preserve the existing purchase_addons mapper, restricted to approved rows."""
	from frappe.model.mapper import get_mapped_doc

	from .contract_variation_integration import lock_root

	comparison = frappe.get_doc("SQ Comparison", source_name)
	comparison.check_permission("read")
	if not frappe.has_permission("Purchase Order", "create"):
		frappe.throw(_("Not permitted to create Purchase Order."), frappe.PermissionError)

	sq, items = approved_po_rows(comparison, supplier_quotation)
	for mr in sorted({row.material_request for row in items if row.get("material_request")}):
		lock_root(mr)
	comparisons = {source_name}
	for row in items:
		comparisons.update(comparison_names(supplier_quotation_item=row.name))
	validate_route(comparisons, "Purchase Order")

	ordered = ordered_quantities([row.name for row in items], lock=True)
	remaining = {
		row.name: max(flt(row.qty) - ordered[row.name] / flt(row.conversion_factor), 0)
		for row in items
		if flt(row.conversion_factor) > 0
	}
	if not any(qty > EPS for qty in remaining.values()):
		frappe.throw(_("There are no remaining approved quantities for this Supplier Quotation."))

	def update_item(source, target, source_parent):
		target.qty = remaining[source.name]
		target.stock_qty = flt(target.qty) * flt(source.conversion_factor)
		if target.meta.has_field("custom_request_for_quotation"):
			target.custom_request_for_quotation = comparison.request_for_quotation

	def set_missing_values(source, target):
		target.ignore_pricing_rule = 1
		target.run_method("set_missing_values")
		if not items_only:
			target.run_method("get_schedule_dates")
		target.run_method("calculate_taxes_and_totals")
		if items_only:
			return
		target.purchase_order_type = "Local" if source.currency == "OMR" else "Import"

		for row in target.items:
			item = frappe.get_doc("Item", row.item_code)
			target.purchase_type = (
				"Material" if item.is_stock_item else "Asset" if item.is_fixed_asset else "Service"
			)
			break
		target.supplier_reference_no = source.quotation_number or ""
		prefix = "LOC" if target.purchase_order_type == "Local" else "IMP"
		series = {"Material": "PO", "Service": "SRV", "Asset": "ASS"}
		if target.purchase_type in series:
			target.naming_series = f"{prefix}-{series[target.purchase_type]}-.YYYY.-.####"

	mapping = {
		"Supplier Quotation": {
			"doctype": "Purchase Order",
			"validation": {"docstatus": ["=", 1], "supplier": ["=", sq.supplier]},
		},
		"Supplier Quotation Item": {
			"doctype": "Purchase Order Item",
			"field_map": {
				"name": "supplier_quotation_item",
				"parent": "supplier_quotation",
				"material_request": "material_request",
				"material_request_item": "material_request_item",
				"sales_order": "sales_order",
				"asset_name": "asset_name",
				"lead_time_days": "lead_time_days",
			},
			"condition": lambda row: remaining.get(row.name, 0) > EPS,
			"postprocess": update_item,
		},
	}
	if not items_only:
		mapping["Purchase Taxes and Charges"] = {"doctype": "Purchase Taxes and Charges"}

	target = get_mapped_doc(
		"Supplier Quotation",
		sq.name,
		mapping,
		target_doc,
		set_missing_values,
	)
	if target.supplier != sq.supplier or target.company != sq.company:
		frappe.throw(_("Purchase Order supplier and company must match the approved quotation."))
	return target


def validate_direct_po_rows(doc, rows):
	"""Validate direct awards at save/submit, independently of buttons and mappers."""
	from .contract_variation_integration import lock_po_roots
	from .vendor_sq_comparison_awards import requires_comparison

	awarded = {}
	comparisons = set()

	for row in rows:
		quotation = row.get("supplier_quotation")
		quotation_item = row.get("supplier_quotation_item")
		names = comparison_names(supplier_quotation_item=quotation_item)
		if not names:
			mr = row.get("material_request")
			if not mr and row.get("material_request_item"):
				mr = frappe.db.get_value("Material Request Item", row.material_request_item, "parent")
			if comparison_names(supplier_quotation=quotation) or requires_comparison(mr):
				frappe.throw(_("Create the Purchase Order from the submitted SQ Comparison using approved quotation rows."))
			continue

		item = frappe.get_doc("Supplier Quotation Item", quotation_item)
		sq = frappe.get_doc("Supplier Quotation", item.parent)
		if (
			not cint(item.get("quote_approval1"))
			or sq.docstatus != 1
			or quotation != sq.name
			or doc.company != sq.company
			or doc.supplier != sq.supplier
			or row.item_code != item.item_code
			or row.uom != item.uom
			or flt(row.conversion_factor) <= 0
			or abs(flt(row.conversion_factor) - flt(item.conversion_factor)) > EPS
			or flt(row.qty) <= 0
			or (row.get("material_request") or "") != (item.get("material_request") or "")
			or (row.get("material_request_item") or "") != (item.get("material_request_item") or "")
		):
			frappe.throw(_("Purchase Order row {0} does not match an approved quotation row.").format(row.idx))
		if row.get("custom_vendor_contract"):
			frappe.throw(_("A direct SQ Comparison Purchase Order cannot reference a Vendor Contract."))
		if row.meta.has_field("custom_request_for_quotation"):
			row.custom_request_for_quotation = item.get("request_for_quotation") or frappe.db.get_value(
				"SQ Comparison", names[0], "request_for_quotation"
			)
		awarded[quotation_item] = item
		comparisons.update(names)

	if not awarded:
		return

	# Always lock MR roots first, consistently with the Vendor Contract save path.
	lock_po_roots(doc, doc.get_doc_before_save())
	validate_route(comparisons, "Purchase Order")

	ordered = ordered_quantities(awarded, exclude=doc.name, lock=True)
	# Include every row on this PO for the same SQ item, even on a submitted update.
	for name, item in awarded.items():
		requested = sum(
			flt(row.qty) * flt(row.conversion_factor)
			for row in doc.items
			if row.get("supplier_quotation_item") == name
		)
		available = flt(item.qty) * flt(item.conversion_factor) - ordered[name]
		if requested > available + EPS:
			frappe.throw(
				_("Approved quotation item {0}: only {1} stock quantity remains.").format(
					name, max(available, 0)
				)
			)
