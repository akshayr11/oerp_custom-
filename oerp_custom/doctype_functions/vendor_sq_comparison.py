# """Approved SQ Comparison to Vendor Contract, Blanket Order and Purchase Order."""
#
# import frappe
# from frappe import _
# from frappe.utils import cint, flt
#
# from oerp_custom.doctype_functions.vendor_sq_comparison_awards import (
# 	EPS,
# 	HEADER_FIELDS,
# 	ROW_FIELDS,
# 	awards,
# 	existing_contract,
# 	installed,
# 	quotation_awards,
# 	requires_comparison,
# 	validate_vendor_contract,
# )
#
#
# @frappe.whitelist(methods=["GET", "POST"])
# def get_contract_awards(source_name: str):
# 	comparison = frappe.get_doc("SQ Comparison", source_name)
# 	comparison.check_permission("read")
# 	result = []
# 	for (mr, sq), rows in awards(comparison).items():
# 		existing = existing_contract(mr, sq)
# 		if existing and not frappe.has_permission("Vendor Contract", "read", existing):
# 			continue
# 		result.append(dict(material_request=mr, supplier_quotation=sq, supplier=rows[0].sq.supplier,
# 						   items=len(quotation_awards(mr, sq)), vendor_contract=existing))
# 	return result
#
#
# @frappe.whitelist(methods=["POST"])
# def make_vendor_contract(source_name: str, material_request: str, supplier_quotation: str):
# 	from oerp_custom.overrides.material_request_contract import mr_contract_type
#
# 	comparison = frappe.get_doc("SQ Comparison", source_name)
# 	comparison.check_permission("read")
# 	if not frappe.has_permission("Vendor Contract", "create"):
# 		frappe.throw(_("Not permitted to create Vendor Contract."), frappe.PermissionError)
#
# 	if not awards(comparison).get((material_request, supplier_quotation)):
# 		frappe.throw(_("No approved quotation items for the selected Material Request and Supplier Quotation."))
#
# 	rows = quotation_awards(material_request, supplier_quotation)
# 	if not rows:
# 		frappe.throw(_("No approved quotation items were found."))
#
# 	existing = existing_contract(material_request, supplier_quotation)
# 	if existing:
# 		frappe.throw(_("Vendor Contract {0} already exists for this award.").format(existing))
#
# 	mr, sq = rows[0].mr, rows[0].sq
# 	contract_type = mr_contract_type(mr)
# 	if not contract_type:
# 		frappe.throw(_("Select a Contract Type on Material Request {0}.").format(mr.name))
#
# 	target = frappe.new_doc("Vendor Contract")
# 	target.update({
# 		"company": mr.company,
# 		"vendor": sq.supplier,
# 		"vendor_name": sq.supplier_name,
# 		"material_request": mr.name,
# 		"service_type": contract_type,
# 		"type_of_service": mr.get("custom_service_type") if contract_type == "Service" else None,
# 		"custom_supplier_quotation": sq.name,
# 		"custom_contract_currency": sq.currency,
# 		"custom_contract_status": "Active",
# 		"vat_applicable": int(any(r.item.get("item_tax_template") for r in rows)),
# 	})
#
# 	for entry in rows:
# 		item = entry.item
# 		target.append("vendor_contract_items_table", {
# 			"item": item.item_code,
# 			"item_name": item.item_name,
# 			"item_description": item.description,
# 			"qty": item.qty,
# 			"uom": item.uom,
# 			"rate": item.rate,
# 			"currency": sq.currency,
# 			"item_tax_template": item.get("item_tax_template"),
# 			"reg_no": item.get("reg_no") or item.get("custom_reg_no"),
# 			"custom_supplier_quotation_item": item.name,
# 			"custom_material_request_item": entry.mr_item,
# 			"custom_cost_center": entry.cost_center,
# 		})
#
# 	target.contract_value = flt(
# 		sum(flt(row.item.qty) * flt(row.item.rate) for row in rows),
# 		target.precision("contract_value"),
# 	)
# 	return target
#
#
# @frappe.whitelist(methods=["GET", "POST"])
# def has_comparison(material_request: str):
# 	frappe.get_doc("Material Request", material_request).check_permission("read")
# 	return requires_comparison(material_request)
#
#
# def copy_header(source, target):
# 	if not target.meta.has_field("custom_supplier_quotation"):
# 		return
# 	for f in HEADER_FIELDS:
# 		target.set(f, source.get(f))
# 	target.custom_material_request = source.material_request
# 	currencies = {r.currency for r in source.vendor_contract_items_table if r.currency}
# 	target.custom_contract_currency = next(iter(currencies)) if len(currencies) == 1 else None
#
#
# def copy_bo_row(source, target, parent):
# 	target.custom_cost_center = source.get("custom_cost_center") or parent.get("cost_center")
# 	if not target.meta.has_field("custom_vendor_contract_item"):
# 		return
# 	for f in ROW_FIELDS:
# 		target.set(f, source.get(f))
# 	target.custom_vendor_contract_item = source.name
#
#
# def validate_blanket_order(doc, method=None):
# 	if not installed():
# 		return
# 	if not doc.get("custom_vendor_contract"):
# 		if doc.get("custom_supplier_quotation"):
# 			frappe.throw(_("A Vendor Contract is required for a Supplier Quotation Blanket Order."))
# 		return
# 	vc = frappe.get_doc("Vendor Contract", doc.custom_vendor_contract)
# 	if not vc.get("custom_supplier_quotation"):
# 		if doc.get("custom_supplier_quotation"):
# 			frappe.throw(_("Blanket Order Supplier Quotation must come from its Vendor Contract."))
# 		return
# 	copy_header(vc, doc)
# 	expected = {r.name: r for r in vc.vendor_contract_items_table
# 				if not vc.get("custom_is_variation_contract") or flt(r.custom_outstanding_qty) > EPS}
# 	actual = [r.get("custom_vendor_contract_item") for r in doc.items]
# 	if len(actual) != len(expected) or set(actual) != set(expected):
# 		frappe.throw(
# 			_("Blanket Order must contain the exact awarded Vendor Contract rows. Create it from the Vendor Contract.")
# 		)
# 	for row in doc.items:
# 		r = expected[row.custom_vendor_contract_item]
# 		qty = r.custom_outstanding_qty if vc.get("custom_is_variation_contract") else r.qty
# 		if row.item_code != r.item or abs(flt(row.qty)-flt(qty)) > EPS or abs(flt(row.rate)-flt(r.rate)) > EPS:
# 			frappe.throw(
# 				_("Blanket Order row {0} does not match its Vendor Contract entitlement.").format(row.idx)
# 			)
# 		copy_bo_row(r, row, vc)
#
#
# def copy_po_row(source, target, parent):
# 	if not parent.get("custom_supplier_quotation"):
# 		return
# 	target.custom_vendor_contract = parent.custom_vendor_contract
# 	target.custom_blanket_order_item = source.name
# 	# Revised orders use the contract/BO chain to avoid consuming the original
# 	# request entitlement a second time. No duplicate custom PO source fields.
# 	revised = cint(parent.get("custom_is_variation"))
# 	quotation_item = source.get("custom_supplier_quotation_item")
# 	target.supplier_quotation_item = None if revised else quotation_item
# 	target.supplier_quotation = parent.custom_supplier_quotation if target.supplier_quotation_item else None
# 	mr_item = source.get("custom_material_request_item")
# 	foc = quotation_item and cint(frappe.db.get_value("Supplier Quotation Item", quotation_item, "is_foc"))
# 	if not revised and not foc and mr_item:
# 		target.material_request_item = mr_item
# 		target.material_request = frappe.db.get_value("Material Request Item", mr_item, "parent")
# 	else:
# 		target.material_request = None
# 		target.material_request_item = None
#
#
# def validate_purchase_order(doc, method=None):
# 	if not installed():
# 		return
# 	from oerp_custom.overrides.blanket_order_rows import resolve_row
# 	old = doc.get_doc_before_save()
# 	historical = {r.name: r for r in old.items} if old and old.docstatus == 1 else {}
# 	orders = {}
# 	for row in doc.items:
# 		if not row.get("blanket_order"):
# 			if row.name in historical:
# 				continue
# 			if row.get("supplier_quotation_item") and frappe.db.exists("SQ Comparison Items", {
# 					"supplier_quotation_item": row.supplier_quotation_item, "docstatus": 1}):
# 				frappe.throw(
# 					_("Create the PO from the approved Vendor Contract's Blanket Order, not from Supplier Quotation.")
# 				)
# 			if row.get("custom_vendor_contract") and frappe.db.get_value("Vendor Contract", row.custom_vendor_contract, "custom_supplier_quotation"):
# 				frappe.throw(_("Create the PO from the awarded Vendor Contract's Blanket Order."))
# 			if requires_comparison(row.get("material_request")):
# 				frappe.throw(
# 					_("Use the approved Vendor Contract's Blanket Order for Material Request {0}.").format(row.material_request)
# 				)
# 			continue
# 		name = row.blanket_order
# 		if name not in orders:
# 			orders[name] = frappe.get_doc("Blanket Order", name)
# 		bo = orders[name]
# 		if not bo.get("custom_supplier_quotation"):
# 			if row.get("supplier_quotation_item") and row.name not in historical and cint(frappe.db.get_value(
# 				"Supplier Quotation Item", row.supplier_quotation_item, "quote_approval1"
# 			)):
# 				frappe.throw(_("Selected Blanket Order does not belong to the approved quotation."))
# 			continue
# 		if bo.get("custom_is_superseded") and row.name in historical:
# 			continue
# 		source = resolve_row(row, bo.items)
# 		copy_po_row(source, row, bo)
# 		if doc.currency != bo.custom_contract_currency:
# 			frappe.throw(
# 				_("Purchase Order currency must match the Blanket Order contract currency ({0}).").format(bo.custom_contract_currency)
# 			)
#
#
# @frappe.whitelist(methods=["POST"])
# def block_direct_sq_po(source_name: str, target_doc: str | dict | None = None):
# 	if installed() and frappe.db.exists("SQ Comparison Items", {"supplier_quotation": source_name, "docstatus": 1}):
# 		frappe.throw(
# 			_("Create a Vendor Contract from the submitted SQ Comparison, then use its Blanket Order.")
# 		)
# 	from erpnext.buying.doctype.supplier_quotation.supplier_quotation import make_purchase_order
# 	return make_purchase_order(source_name, target_doc)
#
#
# @frappe.whitelist(methods=["POST"])
# def block_comparison_po(source_name: str, target_doc: str | dict | None = None):
# 	frappe.throw(_("Create a Vendor Contract from SQ Comparison, then use its Blanket Order."))
#
#
# @frappe.whitelist(methods=["POST"])
# def block_get_comparison_items(
# 	supplier_quotation_comparison_name: str, supplier: str, target_doc: str | dict | None = None
# ):
# 	frappe.throw(_("Create a Vendor Contract from SQ Comparison, then use its Blanket Order."))
#
#
# def before_cancel_comparison(doc, method=None):
# 	if not installed():
# 		return
# 	for quotation in sorted({r.supplier_quotation for r in doc.approved_suppliers if r.supplier_quotation}):
# 		frappe.db.sql("SELECT name FROM `tabSupplier Quotation` WHERE name=%s FOR UPDATE", (quotation,))
# 	linked = frappe.db.sql(
# 		"""SELECT vc.name FROM `tabVendor Contract` vc
# 		JOIN `tabVendor Contract Items Table` i ON i.parent=vc.name
# 		JOIN `tabSQ Comparison Items` a ON a.supplier_quotation_item=i.custom_supplier_quotation_item
# 			AND a.supplier_quotation=vc.custom_supplier_quotation
# 		WHERE vc.docstatus<2 AND a.parent=%s LIMIT 1""",
# 		(doc.name,),
# 	)
# 	if linked:
# 		frappe.throw(
# 			_("Cancel the linked Vendor Contracts before cancelling SQ Comparison {0}.").format(doc.name)
# 		)
#
#
# def clear_cancelled_approval(doc, method=None):
# 	# Upstream cancellation writes 1; reset only items no other submitted comparison awards.
# 	for row in doc.approved_suppliers:
# 		if row.supplier_quotation_item and not frappe.db.exists("SQ Comparison Items", {
# 				"supplier_quotation_item": row.supplier_quotation_item, "parent": ["!=", doc.name], "docstatus": 1}):
# 			frappe.db.set_value("Supplier Quotation Item", row.supplier_quotation_item, "quote_approval1", 0)


# 30th Dec

"""Approved SQ Comparison to Vendor Contract, Blanket Order and Purchase Order."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from .vendor_sq_comparison_routes import (
	comparison_names, linked_documents, lock_comparisons,
	make_comparison_po, validate_direct_po_rows, validate_route,
)

from oerp_custom.doctype_functions.vendor_sq_comparison_awards import (
	EPS,
	HEADER_FIELDS,
	ROW_FIELDS,
	awards,
	existing_contract,
	installed,
	quotation_awards,
	requires_comparison,
	validate_vendor_contract,
)


@frappe.whitelist(methods=["GET", "POST"])
def get_contract_awards(source_name: str):
	comparison = frappe.get_doc("SQ Comparison", source_name)
	comparison.check_permission("read")
	result = []
	for (mr, sq), rows in awards(comparison).items():
		existing = existing_contract(mr, sq)
		if existing and not frappe.has_permission("Vendor Contract", "read", existing):
			continue
		result.append(dict(material_request=mr, supplier_quotation=sq, supplier=rows[0].sq.supplier,
						   items=len(quotation_awards(mr, sq)), vendor_contract=existing))
	return result


@frappe.whitelist(methods=["POST"])
def make_vendor_contract(source_name: str, material_request: str, supplier_quotation: str):
	from .contract_variation_integration import validate_original_contract_duplicate
	from oerp_custom.overrides.material_request_contract import mr_contract_type

	comparison = frappe.get_doc("SQ Comparison", source_name)
	comparison.check_permission("read")
	if not frappe.has_permission("Vendor Contract", "create"):
		frappe.throw(_("Not permitted to create Vendor Contract."), frappe.PermissionError)

	if not awards(comparison).get((material_request, supplier_quotation)):
		frappe.throw(_("No approved quotation items for the selected Material Request and Supplier Quotation."))

	rows = quotation_awards(material_request, supplier_quotation)
	if not rows:
		frappe.throw(_("No approved quotation items were found."))

	validate_original_contract_duplicate(material_request, supplier_quotation)
	comparisons = {source_name}
	for entry in rows:
		comparisons.update(comparison_names(supplier_quotation_item=entry.item.name))
	validate_route(comparisons, "Vendor Contract")

	mr, sq = rows[0].mr, rows[0].sq
	contract_type = mr_contract_type(mr)
	if not contract_type:
		frappe.throw(_("Select a Contract Type on Material Request {0}.").format(mr.name))

	target = frappe.new_doc("Vendor Contract")
	target.update({
		"company": mr.company,
		"vendor": sq.supplier,
		"vendor_name": sq.supplier_name,
		"material_request": mr.name,
		"service_type": contract_type,
		"type_of_service": mr.get("custom_service_type") if contract_type == "Service" else None,
		"custom_supplier_quotation": sq.name,
		"custom_request_for_quotation": comparison.request_for_quotation,
		"custom_contract_currency": sq.currency,
		"custom_contract_status": "Active",
		"vat_applicable": int(any(r.item.get("item_tax_template") for r in rows)),
	})

	for entry in rows:
		item = entry.item
		target.append("vendor_contract_items_table", {
			"item": item.item_code,
			"item_name": item.item_name,
			"item_description": item.description,
			"qty": item.qty,
			"uom": item.uom,
			"rate": item.rate,
			"currency": sq.currency,
			"item_tax_template": item.get("item_tax_template"),
			"reg_no": item.get("reg_no") or item.get("custom_reg_no"),
			"custom_supplier_quotation_item": item.name,
			"custom_material_request_item": entry.mr_item,
			"custom_cost_center": entry.cost_center,
		})

	target.contract_value = flt(
		sum(flt(row.item.qty) * flt(row.item.rate) for row in rows),
		target.precision("contract_value"),
	)
	return target


@frappe.whitelist(methods=["GET", "POST"])
def has_comparison(material_request: str):
	frappe.get_doc("Material Request", material_request).check_permission("read")
	return requires_comparison(material_request)


def copy_header(source, target):
	if not target.meta.has_field("custom_supplier_quotation"):
		return
	for f in HEADER_FIELDS:
		target.set(f, source.get(f))
	target.custom_material_request = source.material_request
	currencies = {r.currency for r in source.vendor_contract_items_table if r.currency}
	target.custom_contract_currency = next(iter(currencies)) if len(currencies) == 1 else None


def copy_bo_row(source, target, parent):
	target.custom_cost_center = source.get("custom_cost_center") or parent.get("cost_center")
	if not target.meta.has_field("custom_vendor_contract_item"):
		return
	for f in ROW_FIELDS:
		target.set(f, source.get(f))
	target.custom_vendor_contract_item = source.name


def validate_blanket_order(doc, method=None):
	if not installed():
		return
	if not doc.get("custom_vendor_contract"):
		if doc.get("custom_supplier_quotation"):
			frappe.throw(_("A Vendor Contract is required for a Supplier Quotation Blanket Order."))
		return
	vc = frappe.get_doc("Vendor Contract", doc.custom_vendor_contract)
	if not vc.get("custom_supplier_quotation"):
		if doc.get("custom_supplier_quotation"):
			frappe.throw(_("Blanket Order Supplier Quotation must come from its Vendor Contract."))
		return
	copy_header(vc, doc)
	expected = {r.name: r for r in vc.vendor_contract_items_table
				if not vc.get("custom_is_variation_contract") or flt(r.custom_outstanding_qty) > EPS}
	actual = [r.get("custom_vendor_contract_item") for r in doc.items]
	if len(actual) != len(expected) or set(actual) != set(expected):
		frappe.throw(
			_("Blanket Order must contain the exact awarded Vendor Contract rows. Create it from the Vendor Contract.")
		)
	for row in doc.items:
		r = expected[row.custom_vendor_contract_item]
		qty = r.custom_outstanding_qty if vc.get("custom_is_variation_contract") else r.qty
		if row.item_code != r.item or abs(flt(row.qty)-flt(qty)) > EPS or abs(flt(row.rate)-flt(r.rate)) > EPS:
			frappe.throw(
				_("Blanket Order row {0} does not match its Vendor Contract entitlement.").format(row.idx)
			)
		copy_bo_row(r, row, vc)


def copy_po_row(source, target, parent):
	if not parent.get("custom_supplier_quotation"):
		return
	target.custom_vendor_contract = parent.custom_vendor_contract
	target.custom_blanket_order_item = source.name
	# Revised orders use the contract/BO chain to avoid consuming the original
	# request entitlement a second time. No duplicate custom PO source fields.
	revised = cint(parent.get("custom_is_variation"))
	quotation_item = source.get("custom_supplier_quotation_item")

	# RFQ is provenance only; it does not affect MR/SQ ordered quantities.
	if target.meta.has_field("custom_request_for_quotation"):
		target.custom_request_for_quotation = None
		if quotation_item:
			target.custom_request_for_quotation = frappe.db.get_value(
				"Supplier Quotation Item",
				quotation_item,
				"request_for_quotation",
			) or frappe.db.get_value(
				"Vendor Contract",
				parent.custom_vendor_contract,
				"custom_request_for_quotation",
			)

	target.supplier_quotation_item = None if revised else quotation_item
	target.supplier_quotation = parent.custom_supplier_quotation if target.supplier_quotation_item else None
	mr_item = source.get("custom_material_request_item")
	foc = quotation_item and cint(frappe.db.get_value("Supplier Quotation Item", quotation_item, "is_foc"))
	if not revised and not foc and mr_item:
		target.material_request_item = mr_item
		target.material_request = frappe.db.get_value("Material Request Item", mr_item, "parent")
	else:
		target.material_request = None
		target.material_request_item = None


def validate_purchase_order(doc, method=None):
	if not installed():
		return
	from oerp_custom.overrides.blanket_order_rows import resolve_row
	old = doc.get_doc_before_save()
	historical = {r.name: r for r in old.items} if old and old.docstatus == 1 else {}
	orders = {}
	direct_rows = []
	for row in doc.items:
		if not row.get("blanket_order"):
			previous = historical.get(row.name)
			source_fields = ("item_code", "supplier_quotation", "supplier_quotation_item", "material_request", "material_request_item", "blanket_order", "custom_vendor_contract", "qty", "conversion_factor")
			if previous and old.supplier == doc.supplier and old.company == doc.company and all(
				previous.get(field) == row.get(field) for field in source_fields
			):
				continue

			if row.meta.has_field("custom_request_for_quotation"):
				row.custom_request_for_quotation = None
			if row.get("custom_vendor_contract") and frappe.db.get_value(
				"Vendor Contract", row.custom_vendor_contract, "custom_supplier_quotation"
			):
				frappe.throw(_("Create the PO from the awarded Vendor Contract's Blanket Order."))
			direct_rows.append(row)
			continue
		name = row.blanket_order
		if name not in orders:
			orders[name] = frappe.get_doc("Blanket Order", name)
		bo = orders[name]
		if not bo.get("custom_supplier_quotation"):
			if row.name not in historical and row.meta.has_field("custom_request_for_quotation"):
				row.custom_request_for_quotation = None
			if row.get("supplier_quotation_item") and row.name not in historical and cint(frappe.db.get_value(
				"Supplier Quotation Item", row.supplier_quotation_item, "quote_approval1"
			)):
				frappe.throw(_("Selected Blanket Order does not belong to the approved quotation."))
			continue
		if bo.get("custom_is_superseded") and row.name in historical:
			continue
		source = resolve_row(row, bo.items)
		copy_po_row(source, row, bo)
		if doc.currency != bo.custom_contract_currency:
			frappe.throw(
				_("Purchase Order currency must match the Blanket Order contract currency ({0}).").format(bo.custom_contract_currency)
			)

	validate_direct_po_rows(doc, direct_rows)


@frappe.whitelist(methods=["POST"])
def block_direct_sq_po(source_name: str, target_doc: str | dict | None = None):
	if installed() and frappe.db.exists("SQ Comparison Items", {"supplier_quotation": source_name, "docstatus": 1}):
		frappe.throw(
			_("Create the Purchase Order or Vendor Contract from the submitted SQ Comparison.")
		)
	from erpnext.buying.doctype.supplier_quotation.supplier_quotation import make_purchase_order
	return make_purchase_order(source_name, target_doc)


@frappe.whitelist(methods=["POST"])
def make_purchase_order(source_name, supplier_quotation, target_doc=None):
	return make_comparison_po(source_name, supplier_quotation, target_doc)


@frappe.whitelist(methods=["POST"])
def block_comparison_po(source_name: str, target_doc: str | dict | None = None):
	# Existing purchase_addons endpoint receives a Supplier Quotation name.
	names = comparison_names(supplier_quotation=source_name)
	if len(names) != 1:
		frappe.throw(_("Open the submitted SQ Comparison and use Create > Purchase Order."))
	return make_comparison_po(names[0], source_name, target_doc)


@frappe.whitelist(methods=["POST"])
def block_get_comparison_items(
	supplier_quotation_comparison_name: str, supplier: str, target_doc: str | dict | None = None
):
	comparison = frappe.get_doc("SQ Comparison", supplier_quotation_comparison_name)
	comparison.check_permission("read")
	quotations = {
		row.supplier_quotation for row in comparison.approved_suppliers
		if row.approved_supplier == supplier and row.supplier_quotation
	}
	if len(quotations) != 1:
		frappe.throw(_("Select the approved Supplier Quotation from SQ Comparison."))
	return make_comparison_po(comparison.name, next(iter(quotations)), target_doc, items_only=True)


def before_cancel_comparison(doc, method=None):
	if not installed():
		return

	lock_comparisons([doc.name])
	links = linked_documents(doc.name, lock=True)
	if links.purchase_orders or links.vendor_contracts:
		frappe.throw(
			_("Cancel the linked Purchase Orders or Vendor Contracts before cancelling SQ Comparison {0}.").format(doc.name)
		)
	for quotation in sorted({r.supplier_quotation for r in doc.approved_suppliers if r.supplier_quotation}):
		frappe.db.sql("SELECT name FROM `tabSupplier Quotation` WHERE name=%s FOR UPDATE", (quotation,))


def clear_cancelled_approval(doc, method=None):
	# Upstream cancellation writes 1; reset only items no other submitted comparison awards.
	for row in doc.approved_suppliers:
		if row.supplier_quotation_item and not frappe.db.exists("SQ Comparison Items", {
				"supplier_quotation_item": row.supplier_quotation_item, "parent": ["!=", doc.name], "docstatus": 1}):
			frappe.db.set_value("Supplier Quotation Item", row.supplier_quotation_item, "quote_approval1", 0)
