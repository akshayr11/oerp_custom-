# from collections import defaultdict
#
# import frappe
# from frappe import _
# from frappe.utils import cint, flt
#
# HEADER_FIELDS = ("custom_supplier_quotation",)
# ROW_FIELDS = ("custom_supplier_quotation_item", "custom_material_request_item")
# EPS = 1e-8
#
#
# def validate_vendor_contract(doc, method=None):
# 	if not installed():
# 		return
# 	previous = doc.get_doc_before_save()
# 	if doc.get("custom_is_variation_contract"):
# 		# The existing variation engine authorizes and generates these internal records.
# 		return
# 	if previous and previous.get("custom_supplier_quotation") and any(doc.get(f) != previous.get(f) for f in HEADER_FIELDS):
# 		frappe.throw(_("The Supplier Quotation of a Vendor Contract cannot be changed."))
# 	if not doc.get("custom_supplier_quotation"):
# 		if any(doc.get(f) for f in HEADER_FIELDS) or any(r.get("custom_supplier_quotation_item") for r in doc.vendor_contract_items_table):
# 			frappe.throw(_("Use Create Vendor Contract from the SQ Comparison."))
# 		if doc.material_request and requires_comparison(doc.material_request):
# 			frappe.throw(
# 				_("Create the Vendor Contract for Material Request {0} from its submitted SQ Comparison.").format(doc.material_request)
# 			)
# 		return
# 	if not doc.material_request:
# 		frappe.throw(_("Material Request is required for an SQ Comparison contract."))
# 	# Lock the MR first, consistently with the variation engine, then the award.
# 	frappe.db.sql("SELECT name FROM `tabMaterial Request` WHERE name=%s FOR UPDATE", (doc.material_request,))
# 	frappe.db.sql("SELECT name FROM `tabSupplier Quotation` WHERE name=%s FOR UPDATE", (doc.custom_supplier_quotation,))
# 	entries = quotation_awards(doc.material_request, doc.custom_supplier_quotation)
# 	if not entries:
# 		frappe.throw(_("No approved rows match this Vendor Contract."))
# 	from oerp_custom.overrides.material_request_contract import mr_contract_type
# 	sq, mr = entries[0].sq, entries[0].mr
# 	if (doc.company, doc.vendor, doc.service_type) != (sq.company, sq.supplier, mr_contract_type(mr)):
# 		frappe.throw(_("Company, supplier and Contract Type must match the approved award."))
# 	if doc.custom_contract_currency != sq.currency:
# 		frappe.throw(_("Contract currency must match the Supplier Quotation."))
# 	existing = existing_contract(mr.name, sq.name, doc.name)
# 	if existing:
# 		frappe.throw(_("Vendor Contract {0} already exists for this award.").format(existing))
# 	expected = {e.item.name: e for e in entries}
# 	actual = [r.custom_supplier_quotation_item for r in doc.vendor_contract_items_table]
# 	if len(actual) != len(expected) or set(actual) != set(expected):
# 		frappe.throw(
# 			_("Vendor Contract must contain exactly the approved Supplier Quotation rows.")
# 		)
# 	for r in doc.vendor_contract_items_table:
# 		entry = expected[r.custom_supplier_quotation_item]
# 		s = entry.item
# 		if (r.item, r.uom, r.currency, r.custom_material_request_item or "") != (
# 				s.item_code, s.uom, sq.currency, entry.mr_item or ""):
# 			frappe.throw(
# 				_("Vendor Contract row {0} does not match its approved quotation row.").format(r.idx)
# 			)
# 		if abs(flt(r.qty) - flt(s.qty)) > EPS or abs(flt(r.rate) - flt(s.rate)) > EPS:
# 			frappe.throw(
# 				_("Approved quantity or rate cannot be changed on Vendor Contract row {0}. Use an approved Variation PR later.").format(r.idx)
# 			)
# 		# Do not allocate the same quote row (or original non-FOC MR row) to multiple contracts,
# 		# even when a second comparison is made for the same RFQ.
# 		duplicate = frappe.db.sql("""SELECT vc.name FROM `tabVendor Contract Items Table` i
# 			JOIN `tabVendor Contract` vc ON vc.name=i.parent
# 			WHERE vc.docstatus<2 AND COALESCE(vc.custom_is_variation_contract,0)=0 AND vc.name!=%s
# 			AND (i.custom_supplier_quotation_item=%s OR (%s=0 AND %s!='' AND i.custom_material_request_item=%s))
# 			LIMIT 1""", (doc.name or "", s.name, cint(s.get("is_foc")), entry.mr_item or "", entry.mr_item or ""))
# 		if duplicate:
# 			frappe.throw(
# 				_("Approved row {0} is already allocated to Vendor Contract {1}.").format(r.idx, duplicate[0][0])
# 			)
# 		legacy = frappe.db.sql("""SELECT vc.name FROM `tabVendor Contract Items Table` i
# 			JOIN `tabVendor Contract` vc ON vc.name=i.parent WHERE vc.docstatus<2
# 			AND vc.name!=%s AND vc.material_request=%s AND i.item=%s
# 			AND COALESCE(vc.custom_is_variation_contract,0)=0
# 			AND COALESCE(i.custom_supplier_quotation_item,'')='' LIMIT 1""",
# 			(doc.name or "", mr.name, s.item_code))
# 		if legacy:
# 			frappe.throw(
# 				_("Existing Vendor Contract {0} has an untracked allocation for item {1}. Reconcile it first.").format(legacy[0][0], s.item_code)
# 			)
# 		direct_po = frappe.db.sql("""SELECT p.name FROM `tabPurchase Order Item` i
# 			JOIN `tabPurchase Order` p ON p.name=i.parent WHERE p.docstatus<2
# 			AND (i.supplier_quotation_item=%s OR (%s=0 AND %s!='' AND i.material_request_item=%s))
# 			AND COALESCE(i.blanket_order,'')='' LIMIT 1""",
# 			(s.name, cint(s.get("is_foc")), entry.mr_item or "", entry.mr_item or ""))
# 		if direct_po:
# 			frappe.throw(
# 				_("Purchase Order {0} already directly references the awarded row. Reconcile it first.").format(direct_po[0][0])
# 			)
# 		r.custom_cost_center = entry.cost_center
# 		# Preserve existing contract VAT policy; quote template is authoritative for awarded contracts.
# 		r.item_tax_template = s.get("item_tax_template") if cint(doc.vat_applicable) else None
# 		if cint(doc.vat_applicable) and not any(e.item.get("item_tax_template") for e in entries):
# 			# When SQ had no item-level VAT template, retain the existing
# 			# explicit Vendor Contract VAT checkbox policy.
# 			from .vendor_contract import get_company_vat_template
# 			r.item_tax_template = get_company_vat_template(doc.company)
#
#
# def requires_comparison(material_request):
# 	if not installed() or not material_request:
# 		return False
# 	return bool(frappe.db.sql("""SELECT c.name FROM `tabSQ Comparison` c
# 		JOIN `tabSQ Comparison Items` i ON i.parent=c.name
# 		WHERE c.docstatus=1 AND i.material_request=%s LIMIT 1""", (material_request,)))
#
#
# def installed():
# 	return frappe.get_meta("Vendor Contract").has_field("custom_supplier_quotation")
#
#
# def awards(comparison):
# 	"""Read exact submitted award rows, not ALL rows of the selected quotation."""
# 	if comparison.docstatus != 1:
# 		frappe.throw(_("SQ Comparison must be submitted."))
# 	rfq = frappe.get_doc("Request for Quotation", comparison.request_for_quotation)
# 	rfq.check_permission("read")
# 	if rfq.docstatus != 1:
# 		frappe.throw(_("Request for Quotation must be submitted."))
# 	quotations = {}
# 	groups = defaultdict(list)
# 	seen = set()
# 	for award in comparison.approved_suppliers:
# 		sq_name = award.supplier_quotation
# 		if not sq_name or not award.supplier_quotation_item:
# 			frappe.throw(_("SQ Comparison row {0} has no quotation item.").format(award.idx))
# 		if sq_name not in quotations:
# 			sq = frappe.get_doc("Supplier Quotation", sq_name)
# 			sq.check_permission("read")
# 			quotations[sq_name] = sq
# 		sq = quotations[sq_name]
# 		item = next((r for r in sq.items if r.name == award.supplier_quotation_item), None)
# 		if not item or sq.docstatus != 1 or sq.company != rfq.company or sq.supplier != award.approved_supplier:
# 			frappe.throw(
# 				_("SQ Comparison row {0} does not match a submitted quotation for the same supplier and company.").format(award.idx)
# 			)
# 		if not cint(item.get("quote_approval1")):
# 			continue
# 		if item.name in seen:
# 			frappe.throw(_("Quotation item {0} was selected more than once.").format(item.name))
# 		seen.add(item.name)
# 		if item.item_code != award.item or flt(item.qty) <= 0 or flt(item.rate) < 0:
# 			frappe.throw(_("Invalid approved quotation item on row {0}.").format(award.idx))
# 		foc = cint(item.get("is_foc"))
# 		if foc and flt(item.rate):
# 			frappe.throw(_("FOC row {0} must have a zero rate.").format(award.idx))
# 		if not foc and item.get("request_for_quotation") != rfq.name:
# 			frappe.throw(
# 				_("Quotation item {0} does not belong to the comparison RFQ.").format(item.name)
# 			)
# 		if foc and item.get("request_for_quotation") not in (None, "", rfq.name):
# 			frappe.throw(_("FOC item {0} belongs to another RFQ.").format(item.name))
# 		mr_name = item.get("material_request") or award.material_request
# 		mr_item = item.get("material_request_item") or award.material_request_item
# 		if award.material_request and mr_name != award.material_request:
# 			frappe.throw(
# 				_("Inconsistent Material Request on comparison row {0}.").format(award.idx)
# 			)
# 		if not mr_name or (not mr_item and not foc):
# 			frappe.throw(
# 				_("Missing Material Request or Material Request Item on comparison row {0}.").format(award.idx)
# 			)
# 		mr = frappe.get_doc("Material Request", mr_name)
# 		mr.check_permission("read")
# 		if mr.docstatus != 1 or mr.company != sq.company or mr.material_request_type != "Purchase" or mr.get("custom_is_contract_variation"):
# 			frappe.throw(
# 				_("Material Request {0} must be a submitted original Purchase Request of the quotation company.").format(mr.name)
# 			)
# 		request_item = next((r for r in mr.items if r.name == mr_item), None)
# 		if mr_item and (not request_item or request_item.item_code != item.item_code):
# 			frappe.throw(
# 				_("Quotation item {0} does not match its Material Request Item.").format(item.name)
# 			)
# 		if not foc and (not request_item or flt(item.stock_qty or item.qty) > flt(request_item.stock_qty or request_item.qty) + EPS):
# 			frappe.throw(_("Approved quantity exceeds Material Request Item {0}.").format(mr_item))
# 		# Existing Blanket Order quantity accounting is explicitly stock-UOM based.
# 		stock_uom = frappe.db.get_value("Item", item.item_code, "stock_uom")
# 		if item.uom != stock_uom or abs(flt(item.conversion_factor) - 1) > EPS:
# 			frappe.throw(
# 				_("Approved item {0} must use stock UOM before creating a Vendor Contract.").format(item.item_code)
# 			)
# 		if not sq.currency:
# 			frappe.throw(_("Supplier Quotation {0} must have a currency.").format(sq.name))
# 		groups[(mr.name, sq.name)].append(frappe._dict(award=award, sq=sq, item=item, mr=mr, mr_item=mr_item,
# 													 cost_center=item.get("cost_center") or (request_item.get("cost_center") if request_item else None)))
# 	return groups
#
#
# def quotation_awards(material_request, supplier_quotation):
# 	"""Resolve the entire approved quotation/MR allocation without storing comparison links."""
# 	comparisons = frappe.db.sql(
# 		"""SELECT DISTINCT c.name FROM `tabSQ Comparison` c
# 		JOIN `tabSQ Comparison Items` i ON i.parent=c.name
# 		WHERE c.docstatus=1 AND i.supplier_quotation=%s
# 		ORDER BY c.name""",
# 		(supplier_quotation,),
# 		pluck=True,
# 	)
# 	entries = {}
# 	for name in comparisons:
# 		comparison = frappe.get_doc("SQ Comparison", name)
# 		comparison.check_permission("read")
# 		for entry in awards(comparison).get((material_request, supplier_quotation), []):
# 			entries[entry.item.name] = entry
# 	return list(entries.values())
#
#
# def existing_contract(mr, quotation, exclude=None):
# 	return frappe.db.get_value("Vendor Contract", {
# 		"custom_supplier_quotation": quotation,
# 		"material_request": mr, "custom_is_variation_contract": 0,
# 		"docstatus": ["<", 2], "name": ["!=", exclude or ""],
# 	}, "name")


# 30th Dec
"""Load approved quotation rows and validate allocations to Vendor Contracts."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt

HEADER_FIELDS = ("custom_supplier_quotation",)
ROW_FIELDS = ("custom_supplier_quotation_item", "custom_material_request_item")
EPS = 1e-8


def validate_vendor_contract(doc, method=None):
	if not installed():
		return
	previous = doc.get_doc_before_save()
	if doc.get("custom_is_variation_contract"):
		# The existing variation engine authorizes and generates these internal records.
		return
	if previous and previous.get("custom_supplier_quotation") and any(doc.get(f) != previous.get(f) for f in HEADER_FIELDS):
		frappe.throw(_("The Supplier Quotation of a Vendor Contract cannot be changed."))
	if not doc.get("custom_supplier_quotation"):
		if any(doc.get(f) for f in HEADER_FIELDS) or any(r.get("custom_supplier_quotation_item") for r in doc.vendor_contract_items_table):
			frappe.throw(_("Use Create Vendor Contract from the SQ Comparison."))
		if doc.material_request and requires_comparison(doc.material_request):
			frappe.throw(
				_("Create the Vendor Contract for Material Request {0} from its submitted SQ Comparison.").format(doc.material_request)
			)
		return
	if not doc.material_request:
		frappe.throw(_("Material Request is required for an SQ Comparison contract."))
	# Lock the MR first, consistently with the variation engine, then the award.
	from .vendor_sq_comparison_routes import comparison_names, validate_route

	frappe.db.sql("SELECT name FROM `tabMaterial Request` WHERE name=%s FOR UPDATE", (doc.material_request,))
	comparisons = set()
	for row in doc.vendor_contract_items_table:
		if row.get("custom_supplier_quotation_item"):
			comparisons.update(comparison_names(supplier_quotation_item=row.custom_supplier_quotation_item))
	validate_route(comparisons, "Vendor Contract")
	frappe.db.sql("SELECT name FROM `tabSupplier Quotation` WHERE name=%s FOR UPDATE", (doc.custom_supplier_quotation,))
	entries = quotation_awards(doc.material_request, doc.custom_supplier_quotation)
	if not entries:
		frappe.throw(_("No approved rows match this Vendor Contract."))
	from oerp_custom.overrides.material_request_contract import mr_contract_type
	sq, mr = entries[0].sq, entries[0].mr
	if (doc.company, doc.vendor, doc.service_type) != (sq.company, sq.supplier, mr_contract_type(mr)):
		frappe.throw(_("Company, supplier and Contract Type must match the approved award."))
	if doc.custom_contract_currency != sq.currency:
		frappe.throw(_("Contract currency must match the Supplier Quotation."))
	existing = existing_contract(mr.name, sq.name, doc.name)
	if existing:
		frappe.throw(_("Vendor Contract {0} already exists for this award.").format(existing))
	expected = {e.item.name: e for e in entries}
	actual = [r.custom_supplier_quotation_item for r in doc.vendor_contract_items_table]
	if len(actual) != len(expected) or set(actual) != set(expected):
		frappe.throw(
			_("Vendor Contract must contain exactly the approved Supplier Quotation rows.")
		)
	for r in doc.vendor_contract_items_table:
		entry = expected[r.custom_supplier_quotation_item]
		s = entry.item
		if (r.item, r.uom, r.currency, r.custom_material_request_item or "") != (
				s.item_code, s.uom, sq.currency, entry.mr_item or ""):
			frappe.throw(
				_("Vendor Contract row {0} does not match its approved quotation row.").format(r.idx)
			)
		if abs(flt(r.qty) - flt(s.qty)) > EPS or abs(flt(r.rate) - flt(s.rate)) > EPS:
			frappe.throw(
				_("Approved quantity or rate cannot be changed on Vendor Contract row {0}. Use an approved Variation PR later.").format(r.idx)
			)
		# Do not allocate the same quote row (or original non-FOC MR row) to multiple contracts,
		# even when a second comparison is made for the same RFQ.
		duplicate = frappe.db.sql("""SELECT vc.name FROM `tabVendor Contract Items Table` i
			JOIN `tabVendor Contract` vc ON vc.name=i.parent
			WHERE vc.docstatus<2 AND COALESCE(vc.custom_is_variation_contract,0)=0 AND vc.name!=%s
			AND (i.custom_supplier_quotation_item=%s OR (%s=0 AND %s!='' AND i.custom_material_request_item=%s))
			LIMIT 1 FOR UPDATE""", (doc.name or "", s.name, cint(s.get("is_foc")), entry.mr_item or "", entry.mr_item or ""))
		if duplicate:
			frappe.throw(
				_("Approved row {0} is already allocated to Vendor Contract {1}.").format(r.idx, duplicate[0][0])
			)
		legacy = frappe.db.sql("""SELECT vc.name FROM `tabVendor Contract Items Table` i
			JOIN `tabVendor Contract` vc ON vc.name=i.parent WHERE vc.docstatus<2
			AND vc.name!=%s AND vc.material_request=%s AND i.item=%s
			AND COALESCE(vc.custom_is_variation_contract,0)=0
			AND COALESCE(i.custom_supplier_quotation_item,'')='' LIMIT 1""",
			(doc.name or "", mr.name, s.item_code))
		if legacy:
			frappe.throw(
				_("Existing Vendor Contract {0} has an untracked allocation for item {1}. Reconcile it first.").format(legacy[0][0], s.item_code)
			)
		direct_po = frappe.db.sql("""SELECT p.name FROM `tabPurchase Order Item` i
			JOIN `tabPurchase Order` p ON p.name=i.parent WHERE p.docstatus<2
			AND (i.supplier_quotation_item=%s OR (%s=0 AND %s!='' AND i.material_request_item=%s))
			AND COALESCE(i.blanket_order,'')='' LIMIT 1""",
			(s.name, cint(s.get("is_foc")), entry.mr_item or "", entry.mr_item or ""))
		if direct_po:
			frappe.throw(
				_("Purchase Order {0} already directly references the awarded row. Reconcile it first.").format(direct_po[0][0])
			)
		r.custom_cost_center = entry.cost_center
		# Preserve existing contract VAT policy; quote template is authoritative for awarded contracts.
		r.item_tax_template = s.get("item_tax_template") if cint(doc.vat_applicable) else None
		if cint(doc.vat_applicable) and not any(e.item.get("item_tax_template") for e in entries):
			# When SQ had no item-level VAT template, retain the existing
			# explicit Vendor Contract VAT checkbox policy.
			from .vendor_contract import get_company_vat_template
			r.item_tax_template = get_company_vat_template(doc.company)


def requires_comparison(material_request):
	if not installed() or not material_request:
		return False
	return bool(frappe.db.sql("""SELECT c.name FROM `tabSQ Comparison` c
		JOIN `tabSQ Comparison Items` i ON i.parent=c.name
		WHERE c.docstatus=1 AND i.material_request=%s LIMIT 1""", (material_request,)))


def installed():
	return frappe.get_meta("Vendor Contract").has_field("custom_supplier_quotation")


def awards(comparison):
	"""Read exact submitted award rows, not ALL rows of the selected quotation."""
	if comparison.docstatus != 1:
		frappe.throw(_("SQ Comparison must be submitted."))
	rfq = frappe.get_doc("Request for Quotation", comparison.request_for_quotation)
	rfq.check_permission("read")
	if rfq.docstatus != 1:
		frappe.throw(_("Request for Quotation must be submitted."))
	quotations = {}
	groups = defaultdict(list)
	seen = set()
	for award in comparison.approved_suppliers:
		sq_name = award.supplier_quotation
		if not sq_name or not award.supplier_quotation_item:
			frappe.throw(_("SQ Comparison row {0} has no quotation item.").format(award.idx))
		if sq_name not in quotations:
			sq = frappe.get_doc("Supplier Quotation", sq_name)
			sq.check_permission("read")
			quotations[sq_name] = sq
		sq = quotations[sq_name]
		item = next((r for r in sq.items if r.name == award.supplier_quotation_item), None)
		if not item or sq.docstatus != 1 or sq.company != rfq.company or sq.supplier != award.approved_supplier:
			frappe.throw(
				_("SQ Comparison row {0} does not match a submitted quotation for the same supplier and company.").format(award.idx)
			)
		if not cint(item.get("quote_approval1")):
			continue
		if item.name in seen:
			frappe.throw(_("Quotation item {0} was selected more than once.").format(item.name))
		seen.add(item.name)
		if item.item_code != award.item or flt(item.qty) <= 0 or flt(item.rate) < 0:
			frappe.throw(_("Invalid approved quotation item on row {0}.").format(award.idx))
		foc = cint(item.get("is_foc"))
		if foc and flt(item.rate):
			frappe.throw(_("FOC row {0} must have a zero rate.").format(award.idx))
		if not foc and item.get("request_for_quotation") != rfq.name:
			frappe.throw(
				_("Quotation item {0} does not belong to the comparison RFQ.").format(item.name)
			)
		if foc and item.get("request_for_quotation") not in (None, "", rfq.name):
			frappe.throw(_("FOC item {0} belongs to another RFQ.").format(item.name))
		mr_name = item.get("material_request") or award.material_request
		mr_item = item.get("material_request_item") or award.material_request_item
		if award.material_request and mr_name != award.material_request:
			frappe.throw(
				_("Inconsistent Material Request on comparison row {0}.").format(award.idx)
			)
		if not mr_name or (not mr_item and not foc):
			frappe.throw(
				_("Missing Material Request or Material Request Item on comparison row {0}.").format(award.idx)
			)
		mr = frappe.get_doc("Material Request", mr_name)
		mr.check_permission("read")
		if mr.docstatus != 1 or mr.company != sq.company or mr.material_request_type != "Purchase" or mr.get("custom_is_contract_variation"):
			frappe.throw(
				_("Material Request {0} must be a submitted original Purchase Request of the quotation company.").format(mr.name)
			)
		request_item = next((r for r in mr.items if r.name == mr_item), None)
		if mr_item and (not request_item or request_item.item_code != item.item_code):
			frappe.throw(
				_("Quotation item {0} does not match its Material Request Item.").format(item.name)
			)
		if not foc and (not request_item or flt(item.stock_qty or item.qty) > flt(request_item.stock_qty or request_item.qty) + EPS):
			frappe.throw(_("Approved quantity exceeds Material Request Item {0}.").format(mr_item))
		# Existing Blanket Order quantity accounting is explicitly stock-UOM based.
		stock_uom = frappe.db.get_value("Item", item.item_code, "stock_uom")
		if item.uom != stock_uom or abs(flt(item.conversion_factor) - 1) > EPS:
			frappe.throw(
				_("Approved item {0} must use stock UOM before creating a Vendor Contract.").format(item.item_code)
			)
		if not sq.currency:
			frappe.throw(_("Supplier Quotation {0} must have a currency.").format(sq.name))
		groups[(mr.name, sq.name)].append(frappe._dict(award=award, sq=sq, item=item, mr=mr, mr_item=mr_item,
													 cost_center=item.get("cost_center") or (request_item.get("cost_center") if request_item else None)))
	return groups


def quotation_awards(material_request, supplier_quotation):
	"""Resolve the entire approved quotation/MR allocation without storing comparison links."""
	comparisons = frappe.db.sql(
		"""SELECT DISTINCT c.name FROM `tabSQ Comparison` c
		JOIN `tabSQ Comparison Items` i ON i.parent=c.name
		WHERE c.docstatus=1 AND i.supplier_quotation=%s
		ORDER BY c.name""",
		(supplier_quotation,),
		pluck=True,
	)
	entries = {}
	for name in comparisons:
		comparison = frappe.get_doc("SQ Comparison", name)
		comparison.check_permission("read")
		for entry in awards(comparison).get((material_request, supplier_quotation), []):
			entries[entry.item.name] = entry
	return list(entries.values())


def existing_contract(mr, quotation, exclude=None):
	return frappe.db.get_value("Vendor Contract", {
		"custom_supplier_quotation": quotation,
		"material_request": mr, "custom_is_variation_contract": 0,
		"docstatus": ["<", 2], "name": ["!=", exclude or ""],
	}, "name")
