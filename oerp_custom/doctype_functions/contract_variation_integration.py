# from collections import defaultdict
#
# import frappe
# from frappe import _
# from frappe.utils import cint, flt, getdate
#
# from . import contract_variation as cv
# from . import contract_variation_queries as cq
# from .contract_variation_rows import approved_mr_rows, blanket_contract_rows, contract_rows
#
#
# def lock_root(root):
#     # Do not require an old unrelated MR to be submitted when validating a normal PO.
#     if root:
#         frappe.db.sql('SELECT name FROM `tabMaterial Request` WHERE name=%s FOR UPDATE',(root,))
#
#
# def mr_for_row(row):
#     direct=row.get('material_request')
#     linked=frappe.db.get_value('Material Request Item',row.get('material_request_item'),'parent') if row.get('material_request_item') else None
#     if direct and linked and direct!=linked:
#         frappe.throw(_('Inconsistent Material Request links on row {0}.').format(row.idx))
#     return direct or linked
#
#
# def is_variation_mr(name):
#     return bool(name and cint(frappe.db.get_value('Material Request',name,'custom_is_contract_variation')))
#
#
# def reject_variation_mr(name):
#     if is_variation_mr(name):
#         frappe.throw(_('Variation MR {0} is an approval record, not a new procurement request.').format(name))
#
#
# def reject_direct_purchase_mr(name):
#     reject_variation_mr(name)
#     from .vendor_sq_comparison import requires_comparison
#     if requires_comparison(name):
#         frappe.throw(_("Use the approved SQ Comparison Vendor Contract and Blanket Order."))
#     if name:
#         lock_root(name)
#         if cv.managed(name,True):
#             frappe.throw(_('Use the active Blanket Order for Material Request {0}.').format(name))
#
#
# def bo_contract(name):
#     return frappe.db.get_value('Blanket Order',name,cv.BO_LINK) if name else None
#
#
# def before_contract_save(doc, method=None):
# 	from oerp_custom.overrides import vendor_contract as original
#
# 	before = doc.get_doc_before_save()
# 	if cint(doc.get("custom_is_variation_contract")):
# 		validate_variation_contract_source(doc)
# 		return
#
# 	if before and before.get("custom_is_variation_contract"):
# 		frappe.throw(_("The variation flag cannot be cleared."))
#
# 	if (
# 		doc.get("custom_contract_status") == "Superseded"
# 		or doc.get("custom_superseded_by")
# 		or doc.get("custom_original_vendor_contract")
# 		or doc.get("custom_previous_vendor_contract")
# 		or doc.get("custom_variation_material_request")
# 	):
# 		frappe.throw(_("Contract revision references are managed by the variation engine."))
#
# 	if doc.get("material_request"):
# 		reject_variation_mr(doc.material_request)
# 		lock_root(doc.material_request)
# 		if cv.managed(doc.material_request, True) and not doc.get("custom_supplier_quotation"):
# 			frappe.throw(_("This MR has a contract variation chain. Do not create another original Vendor Contract."))
#
# 	original.set_contract_value(doc, method)
#
#
# def validate_variation_contract_source(doc):
# 	"""Use the approved Variation MR, not the original Supplier Quotation."""
# 	if not doc.flags.contract_variation_generated:
# 		frappe.throw(_("Variation Vendor Contracts must be generated from an approved Variation MR."))
#
# 	mr = frappe.get_doc("Material Request", doc.material_request)
# 	if mr.docstatus != 1 or mr.workflow_state != "Second Approved" or not mr.get("custom_is_contract_variation"):
# 		frappe.throw(_("Variation Vendor Contract requires an approved Variation MR."))
#
# 	if (
# 		doc.custom_original_vendor_contract != mr.custom_original_vendor_contract
# 		or doc.custom_previous_vendor_contract != mr.custom_previous_vendor_contract
# 		or doc.custom_variation_material_request != mr.name
# 		or doc.custom_contract_currency != mr.custom_variation_currency
# 	):
# 		frappe.throw(_("Variation Vendor Contract chain mismatch."))
#
# 	previous = frappe.get_doc("Vendor Contract", doc.custom_previous_vendor_contract)
# 	if (doc.vendor, doc.company, doc.contract_no, doc.service_type) != (
# 		previous.vendor, previous.get("company") or mr.company, previous.contract_no, previous.service_type
# 	):
# 		frappe.throw(_("Supplier, company, contract number and type cannot change."))
#
# 	if doc.get("custom_supplier_quotation") != previous.get("custom_supplier_quotation"):
# 		frappe.throw(_("The original Supplier Quotation reference cannot change."))
#
# 	if frappe.db.exists("Vendor Contract", {
# 		"material_request": mr.name,
# 		"docstatus": ["<", 2],
# 		"name": ["!=", doc.name or ""],
# 	}):
# 		frappe.throw(_("This Variation MR already has a Vendor Contract."))
#
# 	mr_rows = {row.name: row for row in mr.items}
# 	mapped_rows = approved_mr_rows(doc, mr)
#
# 	previous_rows = {row.name: row for row in previous.vendor_contract_items_table}
# 	committed_value = outstanding_value = 0.0
#
# 	for mr_item, row in mapped_rows.items():
# 		approved = mr_rows[mr_item]
# 		if (
# 			abs(flt(row.qty) - flt(approved.qty)) > cv.EPS
# 			or abs(flt(row.rate) - flt(approved.custom_revised_contract_rate)) > cv.EPS
# 			or row.uom != approved.uom
# 			or row.currency != approved.custom_contract_currency
# 			or (row.get("item_tax_template") or "") != (approved.custom_contract_item_tax_template or "")
# 			or (row.get("reg_no") or "") != (approved.custom_contract_reg_no or "")
# 		):
# 			frappe.throw(_("Contract row {0} differs from the approved Variation MR.").format(row.idx))
#
# 		if row.meta.has_field("custom_material_request_item"):
# 			old_row = previous_rows.get(approved.custom_previous_contract_item)
# 			quotation_item = old_row.get("custom_supplier_quotation_item") if old_row else None
# 			if row.custom_material_request_item != approved.name or (
# 				(row.get("custom_supplier_quotation_item") or "") != (quotation_item or "")
# 			):
# 				frappe.throw(_("Invalid source references on Vendor Contract row {0}.").format(row.idx))
#
# 		row.custom_previously_ordered_qty = flt(approved.custom_cumulative_ordered_qty)
# 		row.custom_previously_ordered_value = flt(approved.custom_cumulative_ordered_value)
# 		if flt(approved.qty) + cv.EPS < row.custom_previously_ordered_qty:
# 			frappe.throw(_("Contract quantity cannot be less than committed quantity."))
#
# 		row.custom_outstanding_qty = max(flt(approved.qty) - row.custom_previously_ordered_qty, 0)
# 		row.custom_outstanding_value = row.custom_outstanding_qty * flt(approved.custom_revised_contract_rate)
# 		row.custom_revised_total_value = row.custom_previously_ordered_value + row.custom_outstanding_value
# 		committed_value += row.custom_previously_ordered_value
# 		outstanding_value += row.custom_outstanding_value
#
# 	for fieldname, value in (
# 		("custom_committed_value", committed_value),
# 		("custom_outstanding_value", outstanding_value),
# 		("custom_revised_contract_value", committed_value + outstanding_value),
# 	):
# 		precision = mr.precision(fieldname)
# 		if flt(value, precision) != flt(mr.get(fieldname), precision):
# 			frappe.throw(_("Contract value differs from the approved Variation MR {0}.").format(mr.name))
#
# 	doc.custom_previously_ordered_value = mr.custom_committed_value
# 	doc.custom_outstanding_contract_value = mr.custom_outstanding_value
# 	doc.contract_value = flt(mr.custom_revised_contract_value, doc.precision("contract_value"))
# 	doc.custom_net_variation_value = mr.custom_net_variation_value
#
#
# def create_blanket_order_on_submit(doc,method=None):
#     """Normal contracts retain the original automatic creation hook exactly."""
#     from oerp_custom.overrides import vendor_contract as original
#     if doc.get('custom_is_variation_contract'):
#         if not doc.flags.contract_variation_generated:
#             frappe.throw(_('Only the variation engine can submit a revised contract.'))
#         return
#     return original.create_blanket_order_on_submit(doc,method)
#
#
# def manual_bo_allowed(name):
#     row=frappe.db.get_value('Vendor Contract',name,['custom_contract_status','custom_is_variation_contract'],as_dict=True)
#     if not row:
#         frappe.throw(_('Vendor Contract not found.'))
#     if row.custom_contract_status=='Superseded' or row.custom_is_variation_contract:
#         frappe.throw(_('Blanket Orders for superseded/revised contracts are managed by the Contract Variation process.'))
#     root=cv.root_for_contract(name)
#     if cv.contract_managed(name):
#         frappe.throw(_('This contract is managed by a pending or applied variation.'))
#
#
# def guard_blanket_order(doc,method=None):
#     name=doc.get(cv.BO_LINK)
#     alias=doc.get('vendor_contract') if doc.meta.has_field('vendor_contract') else None
#     before=doc.get_doc_before_save()
#     if doc.get('custom_is_variation'):
#         if not doc.flags.contract_variation_generated or not name:
#             frappe.throw(_('Variation Blanket Orders must be generated from the approved variation.'))
#         vc=frappe.get_doc('Vendor Contract',name)
#         if not vc.get('custom_is_variation_contract') or vc.docstatus!=1 or vc.custom_variation_material_request!=doc.custom_variation_material_request:
#             frappe.throw(_('Variation Blanket Order does not match the revised Vendor Contract.'))
#         if alias and alias!=name:
#             frappe.throw(_('Blanket Order has conflicting Vendor Contract links.'))
#         expected={r.name:r for r in vc.vendor_contract_items_table if flt(r.custom_outstanding_qty)>cv.EPS}
#         actual=blanket_contract_rows(doc,vc)
#         if set(expected)!=set(actual):
#             frappe.throw(_('Variation Blanket Order items must equal outstanding contract items.'))
#         for key,r in actual.items():
#             v=expected[key]
#             code=f'{v.item} / {v.name}'
#             if abs(flt(r.qty)-flt(v.custom_outstanding_qty))>cv.EPS or abs(flt(r.rate)-flt(v.rate))>cv.EPS or flt(r.ordered_qty):
#                 frappe.throw(_('Incorrect outstanding quantity/rate for {0}.').format(code))
#         return
#     if before and before.get('custom_is_variation'):
#         frappe.throw(_('The variation flag cannot be cleared.'))
#     if doc.get('custom_is_superseded') or doc.get('custom_superseded_by') or doc.get('custom_original_blanket_order') or doc.get('custom_previous_blanket_order') or doc.get('custom_variation_material_request'):
#         frappe.throw(_('Blanket Order revision references are managed automatically.'))
#     for contract in set(filter(None,(name,alias))):
#         root=cv.root_for_contract(contract)
#         lock_root(root)
#         manual_bo_allowed(contract)
#
#
# def guard_history_cancellation(doc,method=None):
#     name=doc.name if doc.doctype=='Vendor Contract' else doc.get(cv.BO_LINK)
#     root=cv.root_for_contract(name)
#     lock_root(root)
#     if (doc.get('custom_is_variation_contract') or doc.get('custom_is_variation') or
#         doc.get('custom_is_superseded') or doc.get('custom_contract_status')=='Superseded' or cv.contract_managed(name,True)):
#         frappe.throw(_('Contract variation history cannot be cancelled. Use a new approved variation.'))
#
#
# def guard_history_update(doc,method=None):
#     name=doc.name if doc.doctype=='Vendor Contract' else doc.get(cv.BO_LINK)
#     before=doc.get_doc_before_save()
#     prior=before.name if before and doc.doctype=='Vendor Contract' else (before.get(cv.BO_LINK) if before else None)
#     roots={cv.root_for_contract(c) for c in (name,prior) if c}
#     for root in sorted(filter(None,roots)):
#         lock_root(root)
#     if (doc.get('custom_is_variation_contract') or doc.get('custom_is_variation') or
#         doc.get('custom_is_superseded') or doc.get('custom_contract_status')=='Superseded' or
#         any(cv.contract_managed(c,True) for c in (name,prior) if c)):
#         frappe.throw(_('Submitted documents in a variation chain cannot be edited directly.'))
#     # Prevent tampering with system-managed fields on normal submitted records.
#     if before:
#         for key in ('custom_is_variation_contract','custom_is_variation','custom_is_superseded',
#                     'custom_contract_status','custom_superseded_by','custom_original_vendor_contract',
#                     'custom_previous_vendor_contract','custom_original_blanket_order','custom_previous_blanket_order',
#                     'custom_variation_material_request','custom_variation_number'):
#             if doc.meta.has_field(key) and doc.get(key)!=before.get(key):
#                 frappe.throw(_('System-managed variation field cannot be changed: {0}.').format(key))
#
#
# def validate_contract_scope(doc,method=None):
#     from oerp_custom.overrides import purchase_order as original
#     rows=doc.get('items') or []
#     if not rows:
#         return
#     if not doc.supplier:
#         return original.validate_contract_scope(doc,method)
#     other=[]
#     previous=doc.get_doc_before_save()
#     old_rows={r.name:r for r in previous.items} if previous and previous.docstatus==1 else {}
#     for row in rows:
#         name=row.get('blanket_order')
#         link=bo_contract(name)
#         if not link:
#             other.append(row)
#             continue
#         old=old_rows.get(row.name)
#         superseded=cint(frappe.db.get_value('Blanket Order',name,'custom_is_superseded'))
#         if superseded:
#             if old and old.get('blanket_order')==name and old.item_code==row.item_code:
#                 # Do not silently relink historical POs, even if their optional
#                 # custom_vendor_contract field was blank in the old version.
#                 continue
#             frappe.throw(_('Blanket Order {0} has been superseded.').format(name))
#         vc=frappe.db.get_value('Vendor Contract',link,['vendor','docstatus','custom_contract_status'],as_dict=True)
#         if not vc or vc.docstatus!=1 or vc.vendor!=doc.supplier or vc.custom_contract_status=='Superseded':
#             frappe.throw(_('Blanket Order {0} does not have a valid Vendor Contract for this supplier.').format(name))
#         if not frappe.db.exists('Vendor Contract Items Table',{'parent':link,'parenttype':'Vendor Contract','item':row.item_code}):
#             frappe.throw(_('Item {0} is not on the Blanket Order Vendor Contract.').format(row.item_code))
#         row.custom_vendor_contract=link
#     if other:
#         contracts=cq.live_contracts_for(doc.supplier)
#         if not contracts:
#             original._reject_orphans(doc,other)
#         else:
#             original._apply_contracts(doc,other,original._contracts_by_item(contracts))
#
#
# # def row_signature(r):
# #     return (r.name,r.item_code,r.get('blanket_order') or '',r.get('custom_vendor_contract') or '',
# #             r.get('uom') or '',flt(r.qty),flt(r.stock_qty),flt(r.conversion_factor),flt(r.rate),
# #             flt(r.get('blanket_order_rate')),flt(r.get('net_amount')),r.get('item_tax_template') or '')
#
# def row_signature(r):
#     return (
#         r.name,
#         r.item_code,
#         r.get("blanket_order") or "",
#         r.get("custom_blanket_order_item") or "",
#         r.get("custom_vendor_contract") or "",
#         r.get("uom") or "",
#         flt(r.qty),
#         flt(r.stock_qty),
#         flt(r.conversion_factor),
#         flt(r.rate),
#         flt(r.get("blanket_order_rate")),
#         flt(r.get("net_amount")),
#         r.get("item_tax_template") or ""
#     )
#
# def lock_po_roots(doc,previous=None):
#     roots=set()
#     rows=list(doc.get('items') or [])+list(previous.get('items') or [] if previous else [])
#     for r in rows:
#         for c in (bo_contract(r.get('blanket_order')),r.get('custom_vendor_contract')):
#             if c:
#                 roots.add(cv.root_for_contract(c))
#         mr=mr_for_row(r)
#         if mr:
#             root=frappe.db.get_value('Material Request',mr,'custom_original_material_request') or mr
#             roots.add(root)
#     roots.discard(None)
#     for root in sorted(roots):
#         lock_root(root)
#     return roots
#
#
# def po_guard(doc,method=None):
#     previous=doc.get_doc_before_save()
#     roots=lock_po_roots(doc,previous)
#     historical_previous=previous if previous and previous.docstatus==1 else None
#     old_rows=historical_previous.get('items') if historical_previous else []
#     names={r.get('blanket_order') for r in list(doc.items)+list(old_rows) if r.get('blanket_order')}
#     for row in doc.items:
#         mr=mr_for_row(row)
#         reject_variation_mr(mr)
#         if mr and cv.managed(mr,True) and not row.get('blanket_order'):
#             frappe.throw(_('Use the active Blanket Order for original MR {0}.').format(mr))
#         contract=row.get('custom_vendor_contract')
#         if contract and not row.get('blanket_order'):
#             state=frappe.db.sql('SELECT custom_contract_status FROM `tabVendor Contract` WHERE name=%s FOR UPDATE',(contract,),as_dict=True)
#             if (state and state[0].custom_contract_status=='Superseded') or cv.contract_managed(contract,True):
#                 frappe.throw(_('Purchase Orders for varied contract {0} must use its active Blanket Order.').format(contract))
#     for name in sorted(names):
#         state=frappe.db.sql('''SELECT custom_is_superseded,custom_vendor_contract,docstatus FROM `tabBlanket Order`
#             WHERE name=%s FOR UPDATE''',(name,),as_dict=True)
#         if not state:
#             frappe.throw(_('Blanket Order {0} not found.').format(name))
#         state=state[0]
#         old=[row_signature(r) for r in old_rows if r.get('blanket_order')==name]
#         new=[row_signature(r) for r in doc.items if r.get('blanket_order')==name]
#         if cint(state.custom_is_superseded):
#             if method=='before_cancel' or not old or sorted(old)!=sorted(new):
#                 frappe.throw(_('Historical PO changes require controlled entitlement reconciliation. Blanket Order {0} is superseded.').format(name))
#             continue
#         if method=='before_cancel':
#             continue  # active PO cancellation releases entitlement through standard ERPNext
#         root=cv.root_for_contract(state.custom_vendor_contract)
#         # Preserve existing normal PO behaviour before the first variation.
#         if not state.custom_vendor_contract or not cv.contract_managed(state.custom_vendor_contract,True):
#             continue
#         ctx=cv.context(root,True,cv.original_contract_of(state.custom_vendor_contract))
#         if ctx.bo!=name or state.docstatus!=1:
#             frappe.throw(_('Use the current submitted active Blanket Order.'))
#         bo=frappe.get_doc('Blanket Order',name,for_update=True)
#         vc=frappe.get_doc('Vendor Contract',ctx.active,for_update=True)
#         from oerp_custom.overrides.blanket_order_rows import (
#             get_po_rows, require_resolved, resolve_row, totals_for_rows,
#         )
#         mapped = blanket_contract_rows(bo, vc)
#         vc_rows = contract_rows(vc)
#         limits = {r.name: r for r in bo.items}
#         contract_by_bo = {row.name: vc_rows[key] for key, row in mapped.items()}
#         if (doc.supplier,doc.company)!=(bo.supplier,bo.company):
#             frappe.throw(_('Purchase Order supplier/company must match the active Blanket Order.'))
#         requested=defaultdict(float)
#         for r in doc.items:
#             if r.get('blanket_order')!=name:
#                 continue
#             code=r.item_code
#             b=resolve_row(r,bo.items)
#             v=contract_by_bo.get(b.name)
#             if not b or not v or not cint(r.get('against_blanket_order')):
#                 frappe.throw(_('Item {0} is not eligible for the active Blanket Order.').format(code))
#             if r.get('custom_vendor_contract') and r.custom_vendor_contract!=vc.name:
#                 frappe.throw(_('PO Vendor Contract must match its Blanket Order.'))
#             if (r.uom!=v.uom or r.stock_uom!=v.uom or abs(flt(r.conversion_factor)-1)>cv.EPS or flt(r.qty)<=0):
#                 frappe.throw(_('PO row {0} must use contract stock UOM and positive qty.').format(r.idx))
#             if doc.currency!=v.currency:
#                 frappe.throw(_('PO currency must match the Vendor Contract currency.'))
#             precision=r.precision('rate')
#             if flt(r.rate,precision)!=flt(b.rate,precision) or flt(r.blanket_order_rate,precision)!=flt(b.rate,precision):
#                 frappe.throw(_('PO rate must match the active Blanket Order for {0}.').format(code))
#             if (r.get('item_tax_template') or '')!=(b.get('custom_item_tax_template') or ''):
#                 frappe.throw(_('PO item tax template must match the active Blanket Order for {0}.').format(code))
#             requested[b.name]+=flt(r.qty)
#         if doc.docstatus!=1:
#             continue
#         # Strict cap applies even if Buying Settings allows excess blanket qty.
#         current, unresolved = totals_for_rows(
#             bo.items, get_po_rows([name], lock=True, exclude_po=doc.name)
#         )
#         require_resolved(unresolved)
#         for key, qty in requested.items():
#             available = flt(limits[key].qty) - current[key].qty
#             if qty > available + cv.EPS:
#                 frappe.throw(_("Blanket Order {0}: row {1} has only {2} available.").format(
#                     name, limits[key].idx, max(available, 0)
#                 ))
#         if not (getdate(bo.from_date)<=getdate(doc.transaction_date)<=getdate(bo.to_date)):
#             frappe.throw(_('Purchase Order date must fall inside the active Blanket Order period.'))
#
#
# # class PurchaseOrderVariationMixin:
# #     """The uploaded tax mixin is not registered in its hooks.py. Apply its
# #     existing helper for varied-contract BO rows before ERPNext computes taxes.
# #     Ordinary orders retain their existing behavior.
# #     """
# #     def set_missing_item_details(self,for_validate=False):
# #         super().set_missing_item_details(for_validate)
# #         if not any(cv.managed(cv.root_for_contract(bo_contract(r.get('blanket_order'))))
# #                    for r in self.get('items') or [] if r.get('blanket_order')):
# #             return
# #         from oerp_custom.overrides.purchase_order import apply_blanket_order_item_tax
# #         apply_blanket_order_item_tax(self)
#
#
#
# # class PurchaseOrderVariationMixin:
# #  old good
#
# #
# #     """Contract PO (rows from a Blanket Order): each row gets the Blanket Order row's rate, cost
# #     center and tax template (none if it has none - never the Item's default tax); with no taxed
# #     row the PO's tax lines are cleared."""
# #
# #     def set_missing_item_details(self, for_validate=False):
# #         super().set_missing_item_details(for_validate)
# #
# #         from oerp_custom.overrides.purchase_order import (
# #             apply_blanket_order_item_tax,
# #             set_contract_po_taxes
# #         )
# #
# #         apply_blanket_order_item_tax(self)
# #         set_contract_po_taxes(self)
# #
# #     def calculate_taxes_and_totals(self):
# #         from oerp_custom.overrides.purchase_order import (
# #             apply_blanket_order_item_tax,
# #             calculate_contract_taxes_and_totals,
# #             set_contract_po_taxes
# #         )
# #
# #         if not any(r.get('blanket_order') for r in self.get('items') or []):
# #             return super().calculate_taxes_and_totals()
# #
# #         apply_blanket_order_item_tax(self)
# #         set_contract_po_taxes(self)
# #         # ERPNext's own calculation would put the Item's default tax template back
# #         calculate_contract_taxes_and_totals(self)
#
# class PurchaseOrderVariationMixin:
#
#     def validate(self):
#         from oerp_custom.overrides.blanket_order_rows import (
#             install_po_validator
#         )
#
#         install_po_validator()
#
#         return super().validate()
#
#     def _validate_oerp_blanket_order_rows(self):
#         from oerp_custom.overrides.blanket_order_rows import (
#             validate_purchase_order_rows
#         )
#
#         return validate_purchase_order_rows(self)
#
#     def set_missing_item_details(
#         self,
#         for_validate=False
#     ):
#         super().set_missing_item_details(for_validate)
#
#         from oerp_custom.overrides.purchase_order import (
#             apply_blanket_order_item_tax,
#             set_contract_po_taxes
#         )
#
#         apply_blanket_order_item_tax(self)
#         set_contract_po_taxes(self)
#
#     def calculate_taxes_and_totals(self):
#         from oerp_custom.overrides.purchase_order import (
#             apply_blanket_order_item_tax,
#             calculate_contract_taxes_and_totals,
#             set_contract_po_taxes
#         )
#
#         if not any(
#             r.get("blanket_order")
#             for r in self.get("items") or []
#         ):
#             return super().calculate_taxes_and_totals()
#
#         apply_blanket_order_item_tax(self)
#         set_contract_po_taxes(self)
#
#         calculate_contract_taxes_and_totals(self)
#
# @frappe.whitelist()
# def make_vendor_contract(source_name,target_doc=None):
#     reject_variation_mr(source_name)
#     from .vendor_sq_comparison import requires_comparison
#     if requires_comparison(source_name):
#         frappe.throw(_("Create the Vendor Contract from the submitted SQ Comparison."))
#     lock_root(source_name)
#     if cv.managed(source_name,True):
#         frappe.throw(_('Use Create Contract Variation for this Material Request.'))
#     from oerp_custom.overrides.material_request_contract import make_vendor_contract as original
#     return original(source_name,target_doc)
#
#
# @frappe.whitelist()
# def make_blanket_order(source_name,target_doc=None):
#     manual_bo_allowed(source_name)
#     from oerp_custom.overrides.vendor_contract import make_blanket_order as original
#     return original(source_name,target_doc)
#
#
# @frappe.whitelist()
# def get_vendor_contract_details(vendor_contract):
#     manual_bo_allowed(vendor_contract)
#     from oerp_custom.overrides.vendor_contract import get_vendor_contract_details as original
#     return original(vendor_contract)
#
#
# @frappe.whitelist()
# def make_purchase_order_from_blanket_order_old(source_name):
#     state=frappe.db.get_value('Blanket Order',source_name,['custom_is_superseded','docstatus',cv.BO_LINK],as_dict=True)
#     if not state or state.docstatus!=1 or state.custom_is_superseded:
#         frappe.throw(_('Use a submitted, non-superseded Blanket Order.'))
#     contract=state.get(cv.BO_LINK)
#     if contract and frappe.db.get_value('Vendor Contract',contract,'custom_contract_status')=='Superseded':
#         frappe.throw(_('Vendor Contract has been superseded.'))
#     if cv.managed(cv.root_for_contract(contract)):
#         bo=frappe.get_doc('Blanket Order',source_name)
#         bo.check_permission('read')
#         if not any(flt(r.qty)-flt(r.ordered_qty)>cv.EPS for r in bo.items):
#             frappe.throw(_('There is no remaining purchasing entitlement.'))
#     from oerp_custom.overrides.purchase_order import make_purchase_order_from_blanket_order as original
#     target=original(source_name)
#     if target.doctype=='Purchase Order' and contract:
#         for row in target.items:
#             row.custom_vendor_contract=contract
#     return target
#
#
# @frappe.whitelist()
# def make_purchase_order_from_blanket_order(source_name):
#     state = frappe.db.get_value(
#         "Blanket Order",
#         source_name,
#         [
#             "custom_is_superseded",
#             "docstatus",
#             cv.BO_LINK
#         ],
#         as_dict=True
#     )
#
#     if (
#         not state
#         or state.docstatus != 1
#         or state.custom_is_superseded
#     ):
#         frappe.throw(
#             _(
#                 "Use a submitted, non-superseded "
#                 "Blanket Order."
#             )
#         )
#
#     contract = state.get(cv.BO_LINK)
#
#     if contract and frappe.db.get_value(
#         "Vendor Contract",
#         contract,
#         "custom_contract_status"
#     ) == "Superseded":
#         frappe.throw(
#             _("Vendor Contract has been superseded.")
#         )
#
#     from oerp_custom.overrides.purchase_order import (
#         make_purchase_order_from_blanket_order as original
#     )
#
#     target = original(source_name)
#
#     if target.doctype == "Purchase Order" and contract:
#         for row in target.items:
#             row.custom_vendor_contract = contract
#
#     return target
#
# @frappe.whitelist()
# def make_purchase_order(source_name,target_doc=None,args=None):
#     reject_direct_purchase_mr(source_name)
#     from oerp_custom.overrides.service_naming import make_purchase_order as original
#     return original(source_name,target_doc=target_doc,args=args)
#
#
# @frappe.whitelist()
# def make_purchase_order_based_on_supplier(source_name,target_doc=None,args=None):
#     reject_direct_purchase_mr(source_name)
#     from erpnext.stock.doctype.material_request.material_request import make_purchase_order_based_on_supplier as original
#     return original(source_name,target_doc=target_doc,args=args)
#
#
# @frappe.whitelist()
# def make_request_for_quotation(source_name,target_doc=None):
#     reject_variation_mr(source_name)
#     from erpnext.stock.doctype.material_request.material_request import make_request_for_quotation as original
#     return original(source_name,target_doc)
#
#
# @frappe.whitelist()
# def make_supplier_quotation(source_name,target_doc=None):
#     reject_variation_mr(source_name)
#     from erpnext.stock.doctype.material_request.material_request import make_supplier_quotation as original
#     return original(source_name,target_doc)
#
#
# @frappe.whitelist()
# def update_material_request_status(name,status):
#     reject_variation_mr(name)
#     from erpnext.stock.doctype.material_request.material_request import update_status as original
#     return original(name,status)
#
#
# def guard_procurement_source(doc,method=None):
#     for row in doc.get('items') or []:
#         reject_variation_mr(mr_for_row(row))
#
#
# @frappe.whitelist()
# def update_child_qty_rate_old(parent_doctype,trans_items,parent_doctype_name,child_docname='items'):
#     """ERPNext v16.7.3 Update Items writes children before parent.save().
#     Block this route BEFORE it writes anything when a contract variation exists.
#     """
#     if parent_doctype=='Purchase Order':
#         doc=frappe.get_doc(parent_doctype,parent_doctype_name)
#         doc.check_permission('write')
#         roots=lock_po_roots(doc)
#         if any(cv.managed(root,True) for root in roots) or any(
#             cint(frappe.db.get_value('Blanket Order',r.blanket_order,'custom_is_superseded'))
#             for r in doc.items if r.get('blanket_order')):
#             frappe.throw(_('Update Items is disabled for POs in a contract variation chain. Use controlled cancellation/reissue or a further contract variation.'))
#     from erpnext.controllers.accounts_controller import update_child_qty_rate as original
#     return original(parent_doctype,trans_items,parent_doctype_name,child_docname)
#
#
# @frappe.whitelist()
# def update_child_qty_rate(
#     parent_doctype,
#     trans_items,
#     parent_doctype_name,
#     child_docname="items"
# ):
#     if parent_doctype == "Purchase Order":
#         doc = frappe.get_doc(
#             parent_doctype,
#             parent_doctype_name
#         )
#
#         doc.check_permission("write")
#
#         roots = lock_po_roots(doc)
#
#         if any(
#             cv.contract_managed(bo_contract(r.get("blanket_order")) or r.get("custom_vendor_contract"), True)
#             or (not r.get("blanket_order") and cv.managed(mr_for_row(r),True))
#             for r in doc.items
#         ) or any(
#             cint(
#                 frappe.db.get_value(
#                     "Blanket Order",
#                     r.blanket_order,
#                     "custom_is_superseded"
#                 )
#             )
#             for r in doc.items
#             if r.get("blanket_order")
#         ):
#             frappe.throw(
#                 _(
#                     "Update Items is disabled for POs in "
#                     "a contract variation chain. Use controlled "
#                     "cancellation/reissue or a further contract variation."
#                 )
#             )
#
#     from erpnext.controllers.accounts_controller import (
#         update_child_qty_rate as original
#     )
#
#     if (
#         parent_doctype != "Purchase Order"
#         or not any(
#             r.get("blanket_order")
#             for r in doc.items
#         )
#     ):
#         return original(
#             parent_doctype,
#             trans_items,
#             parent_doctype_name,
#             child_docname
#         )
#
#     from oerp_custom.overrides.blanket_order_rows import (
#         document_names,
#         sync_balances,
#         validate_purchase_order_rows
#     )
#
#     if (
#         child_docname != "items"
#         or doc.docstatus != 1
#     ):
#         frappe.throw(
#             _("Use a submitted Purchase Order and its Items table.")
#         )
#
#     incoming = frappe.parse_json(trans_items)
#
#     previous_by_name = {
#         r.name: r
#         for r in doc.items
#     }
#
#     proposed = frappe.get_doc(doc.as_dict())
#     proposed.set("items", [])
#
#     seen = set()
#
#     for entry in incoming:
#         if not entry.get("item_code"):
#             continue
#
#         name = entry.get("docname")
#
#         if (
#             not name
#             or name not in previous_by_name
#             or name in seen
#         ):
#             frappe.throw(
#                 _(
#                     "For Blanket Order POs, Update Items can "
#                     "only edit or remove existing rows. "
#                     "Create a new PO from the Blanket Order "
#                     "to add items."
#                 )
#             )
#
#         seen.add(name)
#
#         old = previous_by_name[name]
#
#         if entry.get("item_code") != old.item_code:
#             frappe.throw(
#                 _(
#                     "The source item cannot be changed "
#                     "through Update Items."
#                 )
#             )
#
#         row = proposed.append(
#             "items",
#             old.as_dict()
#         )
#
#         for key in (
#             "qty",
#             "rate",
#             "uom",
#             "conversion_factor"
#         ):
#             if key in entry:
#                 row.set(key, entry[key])
#
#         row.stock_qty = (
#             flt(row.qty)
#             * flt(row.conversion_factor)
#         )
#
#     validate_purchase_order_rows(
#         proposed,
#         previous=doc
#     )
#
#     affected = document_names(doc)
#
#     result = original(
#         parent_doctype,
#         trans_items,
#         parent_doctype_name,
#         child_docname
#     )
#
#     sync_balances(affected)
#
#     return result
#

# 30th dec

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from . import contract_variation as cv
from . import contract_variation_queries as cq
from .contract_variation_rows import approved_mr_rows, blanket_contract_rows, contract_rows


def lock_root(root):
    # Do not require an old unrelated MR to be submitted when validating a normal PO.
    if root:
        frappe.db.sql('SELECT name FROM `tabMaterial Request` WHERE name=%s FOR UPDATE',(root,))


def mr_for_row(row):
    direct=row.get('material_request')
    linked=frappe.db.get_value('Material Request Item',row.get('material_request_item'),'parent') if row.get('material_request_item') else None
    if direct and linked and direct!=linked:
        frappe.throw(_('Inconsistent Material Request links on row {0}.').format(row.idx))
    return direct or linked


def is_variation_mr(name):
    return bool(name and cint(frappe.db.get_value('Material Request',name,'custom_is_contract_variation')))


def reject_variation_mr(name):
    if is_variation_mr(name):
        frappe.throw(_('Variation MR {0} is an approval record, not a new procurement request.').format(name))


def reject_direct_purchase_mr(name):
    reject_variation_mr(name)
    from .vendor_sq_comparison import requires_comparison
    if requires_comparison(name):
        frappe.throw(_("Create from the submitted SQ Comparison, or use its Vendor Contract Blanket Order."))
    if name:
        lock_root(name)
        if cv.managed(name,True):
            frappe.throw(_('Use the active Blanket Order for Material Request {0}.').format(name))


def bo_contract(name):
    return frappe.db.get_value('Blanket Order',name,cv.BO_LINK) if name else None


def validate_original_contract_duplicate(material_request, supplier_quotation=None, exclude=None):
	"""Prevent duplicate original contracts without blocking separate approved awards."""
	if not material_request:
		return

	# Serialize creation and validation for the same Material Request.
	lock_root(material_request)

	query = """
		SELECT name, custom_supplier_quotation
		FROM `tabVendor Contract`
		WHERE material_request = %s
			AND docstatus < 2
			AND COALESCE(custom_is_variation_contract, 0) = 0
			AND name != %s
	"""
	values = [material_request, exclude or ""]

	if supplier_quotation:
		# SQ awards can coexist only with other distinct SQ awards, never direct contracts.
		query += """
			AND (
				COALESCE(custom_supplier_quotation, '') = ''
				OR custom_supplier_quotation = %s
			)
		"""
		values.append(supplier_quotation)

	existing = frappe.db.sql(query + " LIMIT 1 FOR UPDATE", tuple(values), as_dict=True)
	if not existing:
		return

	contract = existing[0]
	if not supplier_quotation:
		frappe.throw(
			_("Material Request {0} already has Vendor Contract {1}. Use the existing contract or Create Contract Variation.").format(
				material_request, contract.name
			)
		)

	if not contract.custom_supplier_quotation:
		frappe.throw(
			_("Material Request {0} already has direct Vendor Contract {1}. Reconcile it before creating contracts from SQ Comparison.").format(
				material_request, contract.name
			)
		)

	frappe.throw(
		_("Vendor Contract {0} already exists for Supplier Quotation {1} and Material Request {2}.").format(
			contract.name, supplier_quotation, material_request
		)
	)


def before_contract_save(doc, method=None):
	from oerp_custom.overrides import vendor_contract as original

	before = doc.get_doc_before_save()
	if cint(doc.get("custom_is_variation_contract")):
		validate_variation_contract_source(doc)
		return

	if before and before.get("custom_is_variation_contract"):
		frappe.throw(_("The variation flag cannot be cleared."))

	if (
		doc.get("custom_contract_status") == "Superseded"
		or doc.get("custom_superseded_by")
		or doc.get("custom_original_vendor_contract")
		or doc.get("custom_previous_vendor_contract")
		or doc.get("custom_variation_material_request")
	):
		frappe.throw(_("Contract revision references are managed by the variation engine."))

	if doc.get("material_request"):
		reject_variation_mr(doc.material_request)
		validate_original_contract_duplicate(
			doc.material_request, doc.get("custom_supplier_quotation"), doc.name
		)
		if cv.managed(doc.material_request, True) and not doc.get("custom_supplier_quotation"):
			frappe.throw(_("This MR has a contract variation chain. Do not create another original Vendor Contract."))

	original.set_contract_value(doc, method)


def validate_variation_contract_source(doc):
	"""Use the approved Variation MR, not the original Supplier Quotation."""
	if not doc.flags.contract_variation_generated:
		frappe.throw(_("Variation Vendor Contracts must be generated from an approved Variation MR."))

	mr = frappe.get_doc("Material Request", doc.material_request)
	if mr.docstatus != 1 or mr.workflow_state != "Second Approved" or not mr.get("custom_is_contract_variation"):
		frappe.throw(_("Variation Vendor Contract requires an approved Variation MR."))

	if (
		doc.custom_original_vendor_contract != mr.custom_original_vendor_contract
		or doc.custom_previous_vendor_contract != mr.custom_previous_vendor_contract
		or doc.custom_variation_material_request != mr.name
		or doc.custom_contract_currency != mr.custom_variation_currency
	):
		frappe.throw(_("Variation Vendor Contract chain mismatch."))

	previous = frappe.get_doc("Vendor Contract", doc.custom_previous_vendor_contract)
	if (doc.vendor, doc.company, doc.contract_no, doc.service_type) != (
		previous.vendor, previous.get("company") or mr.company, previous.contract_no, previous.service_type
	):
		frappe.throw(_("Supplier, company, contract number and type cannot change."))

	if doc.get("custom_supplier_quotation") != previous.get("custom_supplier_quotation"):
		frappe.throw(_("The original Supplier Quotation reference cannot change."))

	if frappe.db.exists("Vendor Contract", {
		"material_request": mr.name,
		"docstatus": ["<", 2],
		"name": ["!=", doc.name or ""],
	}):
		frappe.throw(_("This Variation MR already has a Vendor Contract."))

	mr_rows = {row.name: row for row in mr.items}
	mapped_rows = approved_mr_rows(doc, mr)

	previous_rows = {row.name: row for row in previous.vendor_contract_items_table}
	committed_value = outstanding_value = 0.0

	for mr_item, row in mapped_rows.items():
		approved = mr_rows[mr_item]
		if (
			abs(flt(row.qty) - flt(approved.qty)) > cv.EPS
			or abs(flt(row.rate) - flt(approved.custom_revised_contract_rate)) > cv.EPS
			or row.uom != approved.uom
			or row.currency != approved.custom_contract_currency
			or (row.get("item_tax_template") or "") != (approved.custom_contract_item_tax_template or "")
			or (row.get("reg_no") or "") != (approved.custom_contract_reg_no or "")
		):
			frappe.throw(_("Contract row {0} differs from the approved Variation MR.").format(row.idx))

		if row.meta.has_field("custom_material_request_item"):
			old_row = previous_rows.get(approved.custom_previous_contract_item)
			quotation_item = old_row.get("custom_supplier_quotation_item") if old_row else None
			if row.custom_material_request_item != approved.name or (
				(row.get("custom_supplier_quotation_item") or "") != (quotation_item or "")
			):
				frappe.throw(_("Invalid source references on Vendor Contract row {0}.").format(row.idx))

		row.custom_previously_ordered_qty = flt(approved.custom_cumulative_ordered_qty)
		row.custom_previously_ordered_value = flt(approved.custom_cumulative_ordered_value)
		if flt(approved.qty) + cv.EPS < row.custom_previously_ordered_qty:
			frappe.throw(_("Contract quantity cannot be less than committed quantity."))

		row.custom_outstanding_qty = max(flt(approved.qty) - row.custom_previously_ordered_qty, 0)
		row.custom_outstanding_value = row.custom_outstanding_qty * flt(approved.custom_revised_contract_rate)
		row.custom_revised_total_value = row.custom_previously_ordered_value + row.custom_outstanding_value
		committed_value += row.custom_previously_ordered_value
		outstanding_value += row.custom_outstanding_value

	for fieldname, value in (
		("custom_committed_value", committed_value),
		("custom_outstanding_value", outstanding_value),
		("custom_revised_contract_value", committed_value + outstanding_value),
	):
		precision = mr.precision(fieldname)
		if flt(value, precision) != flt(mr.get(fieldname), precision):
			frappe.throw(_("Contract value differs from the approved Variation MR {0}.").format(mr.name))

	doc.custom_previously_ordered_value = mr.custom_committed_value
	doc.custom_outstanding_contract_value = mr.custom_outstanding_value
	doc.contract_value = flt(mr.custom_revised_contract_value, doc.precision("contract_value"))
	doc.custom_net_variation_value = mr.custom_net_variation_value


def create_blanket_order_on_submit(doc,method=None):
    """Normal contracts retain the original automatic creation hook exactly."""
    from oerp_custom.overrides import vendor_contract as original
    if doc.get('custom_is_variation_contract'):
        if not doc.flags.contract_variation_generated:
            frappe.throw(_('Only the variation engine can submit a revised contract.'))
        return
    return original.create_blanket_order_on_submit(doc,method)


def manual_bo_allowed(name):
    row=frappe.db.get_value('Vendor Contract',name,['custom_contract_status','custom_is_variation_contract'],as_dict=True)
    if not row:
        frappe.throw(_('Vendor Contract not found.'))
    if row.custom_contract_status=='Superseded' or row.custom_is_variation_contract:
        frappe.throw(_('Blanket Orders for superseded/revised contracts are managed by the Contract Variation process.'))
    root=cv.root_for_contract(name)
    if cv.contract_managed(name):
        frappe.throw(_('This contract is managed by a pending or applied variation.'))


def guard_blanket_order(doc,method=None):
    name=doc.get(cv.BO_LINK)
    alias=doc.get('vendor_contract') if doc.meta.has_field('vendor_contract') else None
    before=doc.get_doc_before_save()
    if doc.get('custom_is_variation'):
        if not doc.flags.contract_variation_generated or not name:
            frappe.throw(_('Variation Blanket Orders must be generated from the approved variation.'))
        vc=frappe.get_doc('Vendor Contract',name)
        if not vc.get('custom_is_variation_contract') or vc.docstatus!=1 or vc.custom_variation_material_request!=doc.custom_variation_material_request:
            frappe.throw(_('Variation Blanket Order does not match the revised Vendor Contract.'))
        if alias and alias!=name:
            frappe.throw(_('Blanket Order has conflicting Vendor Contract links.'))
        expected={r.name:r for r in vc.vendor_contract_items_table if flt(r.custom_outstanding_qty)>cv.EPS}
        actual=blanket_contract_rows(doc,vc)
        if set(expected)!=set(actual):
            frappe.throw(_('Variation Blanket Order items must equal outstanding contract items.'))
        for key,r in actual.items():
            v=expected[key]
            code=f'{v.item} / {v.name}'
            if abs(flt(r.qty)-flt(v.custom_outstanding_qty))>cv.EPS or abs(flt(r.rate)-flt(v.rate))>cv.EPS or flt(r.ordered_qty):
                frappe.throw(_('Incorrect outstanding quantity/rate for {0}.').format(code))
        return
    if before and before.get('custom_is_variation'):
        frappe.throw(_('The variation flag cannot be cleared.'))
    if doc.get('custom_is_superseded') or doc.get('custom_superseded_by') or doc.get('custom_original_blanket_order') or doc.get('custom_previous_blanket_order') or doc.get('custom_variation_material_request'):
        frappe.throw(_('Blanket Order revision references are managed automatically.'))
    for contract in set(filter(None,(name,alias))):
        root=cv.root_for_contract(contract)
        lock_root(root)
        manual_bo_allowed(contract)


def guard_history_cancellation(doc,method=None):
    name=doc.name if doc.doctype=='Vendor Contract' else doc.get(cv.BO_LINK)
    root=cv.root_for_contract(name)
    lock_root(root)
    if (doc.get('custom_is_variation_contract') or doc.get('custom_is_variation') or
        doc.get('custom_is_superseded') or doc.get('custom_contract_status')=='Superseded' or cv.contract_managed(name,True)):
        frappe.throw(_('Contract variation history cannot be cancelled. Use a new approved variation.'))


def guard_history_update(doc,method=None):
    name=doc.name if doc.doctype=='Vendor Contract' else doc.get(cv.BO_LINK)
    before=doc.get_doc_before_save()
    prior=before.name if before and doc.doctype=='Vendor Contract' else (before.get(cv.BO_LINK) if before else None)
    roots={cv.root_for_contract(c) for c in (name,prior) if c}
    for root in sorted(filter(None,roots)):
        lock_root(root)
    if (doc.get('custom_is_variation_contract') or doc.get('custom_is_variation') or
        doc.get('custom_is_superseded') or doc.get('custom_contract_status')=='Superseded' or
        any(cv.contract_managed(c,True) for c in (name,prior) if c)):
        frappe.throw(_('Submitted documents in a variation chain cannot be edited directly.'))
    # Prevent tampering with system-managed fields on normal submitted records.
    if before:
        for key in ('custom_is_variation_contract','custom_is_variation','custom_is_superseded',
                    'custom_contract_status','custom_superseded_by','custom_original_vendor_contract',
                    'custom_previous_vendor_contract','custom_original_blanket_order','custom_previous_blanket_order',
                    'custom_variation_material_request','custom_variation_number'):
            if doc.meta.has_field(key) and doc.get(key)!=before.get(key):
                frappe.throw(_('System-managed variation field cannot be changed: {0}.').format(key))


def validate_contract_scope(doc,method=None):
    from oerp_custom.overrides import purchase_order as original
    rows=doc.get('items') or []
    if not rows:
        return
    if not doc.supplier:
        return original.validate_contract_scope(doc,method)
    other=[]
    previous=doc.get_doc_before_save()
    old_rows={r.name:r for r in previous.items} if previous and previous.docstatus==1 else {}
    for row in rows:
        name=row.get('blanket_order')
        link=bo_contract(name)
        if not link:
            if not name and row.get("supplier_quotation_item"):
                from .vendor_sq_comparison_routes import comparison_names
                if comparison_names(supplier_quotation_item=row.supplier_quotation_item):
                    # Direct approved PO rows are not automatically assigned an unrelated contract.
                    continue
            other.append(row)
            continue
        old=old_rows.get(row.name)
        superseded=cint(frappe.db.get_value('Blanket Order',name,'custom_is_superseded'))
        if superseded:
            if old and old.get('blanket_order')==name and old.item_code==row.item_code:
                # Do not silently relink historical POs, even if their optional
                # custom_vendor_contract field was blank in the old version.
                continue
            frappe.throw(_('Blanket Order {0} has been superseded.').format(name))
        vc=frappe.db.get_value('Vendor Contract',link,['vendor','docstatus','custom_contract_status'],as_dict=True)
        if not vc or vc.docstatus!=1 or vc.vendor!=doc.supplier or vc.custom_contract_status=='Superseded':
            frappe.throw(_('Blanket Order {0} does not have a valid Vendor Contract for this supplier.').format(name))
        if not frappe.db.exists('Vendor Contract Items Table',{'parent':link,'parenttype':'Vendor Contract','item':row.item_code}):
            frappe.throw(_('Item {0} is not on the Blanket Order Vendor Contract.').format(row.item_code))
        row.custom_vendor_contract=link
    if other:
        contracts=cq.live_contracts_for(doc.supplier)
        if not contracts:
            original._reject_orphans(doc,other)
        else:
            original._apply_contracts(doc,other,original._contracts_by_item(contracts))


# def row_signature(r):
#     return (r.name,r.item_code,r.get('blanket_order') or '',r.get('custom_vendor_contract') or '',
#             r.get('uom') or '',flt(r.qty),flt(r.stock_qty),flt(r.conversion_factor),flt(r.rate),
#             flt(r.get('blanket_order_rate')),flt(r.get('net_amount')),r.get('item_tax_template') or '')

def row_signature(r):
    return (
        r.name,
        r.item_code,
        r.get("blanket_order") or "",
        r.get("custom_blanket_order_item") or "",
        r.get("custom_vendor_contract") or "",
        r.get("uom") or "",
        flt(r.qty),
        flt(r.stock_qty),
        flt(r.conversion_factor),
        flt(r.rate),
        flt(r.get("blanket_order_rate")),
        flt(r.get("net_amount")),
        r.get("item_tax_template") or ""
    )

def lock_po_roots(doc,previous=None):
    roots=set()
    rows=list(doc.get('items') or [])+list(previous.get('items') or [] if previous else [])
    for r in rows:
        for c in (bo_contract(r.get('blanket_order')),r.get('custom_vendor_contract')):
            if c:
                roots.add(cv.root_for_contract(c))
        mr=mr_for_row(r)
        if mr:
            root=frappe.db.get_value('Material Request',mr,'custom_original_material_request') or mr
            roots.add(root)
    roots.discard(None)
    for root in sorted(roots):
        lock_root(root)
    return roots


def po_guard(doc,method=None):
    previous=doc.get_doc_before_save()
    roots=lock_po_roots(doc,previous)
    historical_previous=previous if previous and previous.docstatus==1 else None
    old_rows=historical_previous.get('items') if historical_previous else []
    names={r.get('blanket_order') for r in list(doc.items)+list(old_rows) if r.get('blanket_order')}
    for row in doc.items:
        mr=mr_for_row(row)
        reject_variation_mr(mr)
        if mr and cv.managed(mr,True) and not row.get('blanket_order'):
            frappe.throw(_('Use the active Blanket Order for original MR {0}.').format(mr))
        contract=row.get('custom_vendor_contract')
        if contract and not row.get('blanket_order'):
            state=frappe.db.sql('SELECT custom_contract_status FROM `tabVendor Contract` WHERE name=%s FOR UPDATE',(contract,),as_dict=True)
            if (state and state[0].custom_contract_status=='Superseded') or cv.contract_managed(contract,True):
                frappe.throw(_('Purchase Orders for varied contract {0} must use its active Blanket Order.').format(contract))
    for name in sorted(names):
        state=frappe.db.sql('''SELECT custom_is_superseded,custom_vendor_contract,docstatus FROM `tabBlanket Order`
            WHERE name=%s FOR UPDATE''',(name,),as_dict=True)
        if not state:
            frappe.throw(_('Blanket Order {0} not found.').format(name))
        state=state[0]
        old=[row_signature(r) for r in old_rows if r.get('blanket_order')==name]
        new=[row_signature(r) for r in doc.items if r.get('blanket_order')==name]
        if cint(state.custom_is_superseded):
            if method=='before_cancel' or not old or sorted(old)!=sorted(new):
                frappe.throw(_('Historical PO changes require controlled entitlement reconciliation. Blanket Order {0} is superseded.').format(name))
            continue
        if method=='before_cancel':
            continue  # active PO cancellation releases entitlement through standard ERPNext
        root=cv.root_for_contract(state.custom_vendor_contract)
        # Preserve existing normal PO behaviour before the first variation.
        if not state.custom_vendor_contract or not cv.contract_managed(state.custom_vendor_contract,True):
            continue
        ctx=cv.context(root,True,cv.original_contract_of(state.custom_vendor_contract))
        if ctx.bo!=name or state.docstatus!=1:
            frappe.throw(_('Use the current submitted active Blanket Order.'))
        bo=frappe.get_doc('Blanket Order',name,for_update=True)
        vc=frappe.get_doc('Vendor Contract',ctx.active,for_update=True)
        from oerp_custom.overrides.blanket_order_rows import (
            get_po_rows, require_resolved, resolve_row, totals_for_rows,
        )
        mapped = blanket_contract_rows(bo, vc)
        vc_rows = contract_rows(vc)
        limits = {r.name: r for r in bo.items}
        contract_by_bo = {row.name: vc_rows[key] for key, row in mapped.items()}
        if (doc.supplier,doc.company)!=(bo.supplier,bo.company):
            frappe.throw(_('Purchase Order supplier/company must match the active Blanket Order.'))
        requested=defaultdict(float)
        for r in doc.items:
            if r.get('blanket_order')!=name:
                continue
            code=r.item_code
            b=resolve_row(r,bo.items)
            v=contract_by_bo.get(b.name)
            if not b or not v or not cint(r.get('against_blanket_order')):
                frappe.throw(_('Item {0} is not eligible for the active Blanket Order.').format(code))
            if r.get('custom_vendor_contract') and r.custom_vendor_contract!=vc.name:
                frappe.throw(_('PO Vendor Contract must match its Blanket Order.'))
            if (r.uom!=v.uom or r.stock_uom!=v.uom or abs(flt(r.conversion_factor)-1)>cv.EPS or flt(r.qty)<=0):
                frappe.throw(_('PO row {0} must use contract stock UOM and positive qty.').format(r.idx))
            if doc.currency!=v.currency:
                frappe.throw(_('PO currency must match the Vendor Contract currency.'))
            precision=r.precision('rate')
            if flt(r.rate,precision)!=flt(b.rate,precision) or flt(r.blanket_order_rate,precision)!=flt(b.rate,precision):
                frappe.throw(_('PO rate must match the active Blanket Order for {0}.').format(code))
            if (r.get('item_tax_template') or '')!=(b.get('custom_item_tax_template') or ''):
                frappe.throw(_('PO item tax template must match the active Blanket Order for {0}.').format(code))
            requested[b.name]+=flt(r.qty)
        if doc.docstatus!=1:
            continue
        # Strict cap applies even if Buying Settings allows excess blanket qty.
        current, unresolved = totals_for_rows(
            bo.items, get_po_rows([name], lock=True, exclude_po=doc.name)
        )
        require_resolved(unresolved)
        for key, qty in requested.items():
            available = flt(limits[key].qty) - current[key].qty
            if qty > available + cv.EPS:
                frappe.throw(_("Blanket Order {0}: row {1} has only {2} available.").format(
                    name, limits[key].idx, max(available, 0)
                ))
        if not (getdate(bo.from_date)<=getdate(doc.transaction_date)<=getdate(bo.to_date)):
            frappe.throw(_('Purchase Order date must fall inside the active Blanket Order period.'))


# class PurchaseOrderVariationMixin:
#     """The uploaded tax mixin is not registered in its hooks.py. Apply its
#     existing helper for varied-contract BO rows before ERPNext computes taxes.
#     Ordinary orders retain their existing behavior.
#     """
#     def set_missing_item_details(self,for_validate=False):
#         super().set_missing_item_details(for_validate)
#         if not any(cv.managed(cv.root_for_contract(bo_contract(r.get('blanket_order'))))
#                    for r in self.get('items') or [] if r.get('blanket_order')):
#             return
#         from oerp_custom.overrides.purchase_order import apply_blanket_order_item_tax
#         apply_blanket_order_item_tax(self)



# class PurchaseOrderVariationMixin:
#  old good

#
#     """Contract PO (rows from a Blanket Order): each row gets the Blanket Order row's rate, cost
#     center and tax template (none if it has none - never the Item's default tax); with no taxed
#     row the PO's tax lines are cleared."""
#
#     def set_missing_item_details(self, for_validate=False):
#         super().set_missing_item_details(for_validate)
#
#         from oerp_custom.overrides.purchase_order import (
#             apply_blanket_order_item_tax,
#             set_contract_po_taxes
#         )
#
#         apply_blanket_order_item_tax(self)
#         set_contract_po_taxes(self)
#
#     def calculate_taxes_and_totals(self):
#         from oerp_custom.overrides.purchase_order import (
#             apply_blanket_order_item_tax,
#             calculate_contract_taxes_and_totals,
#             set_contract_po_taxes
#         )
#
#         if not any(r.get('blanket_order') for r in self.get('items') or []):
#             return super().calculate_taxes_and_totals()
#
#         apply_blanket_order_item_tax(self)
#         set_contract_po_taxes(self)
#         # ERPNext's own calculation would put the Item's default tax template back
#         calculate_contract_taxes_and_totals(self)

class PurchaseOrderVariationMixin:

    def validate(self):
        from oerp_custom.overrides.blanket_order_rows import (
            install_po_validator
        )

        install_po_validator()

        return super().validate()

    def _validate_oerp_blanket_order_rows(self):
        from oerp_custom.overrides.blanket_order_rows import (
            validate_purchase_order_rows
        )

        return validate_purchase_order_rows(self)

    def set_missing_item_details(
        self,
        for_validate=False
    ):
        super().set_missing_item_details(for_validate)

        from oerp_custom.overrides.purchase_order import (
            apply_blanket_order_item_tax,
            set_contract_po_taxes
        )

        apply_blanket_order_item_tax(self)
        set_contract_po_taxes(self)

    def calculate_taxes_and_totals(self):
        from oerp_custom.overrides.purchase_order import (
            apply_blanket_order_item_tax,
            calculate_contract_taxes_and_totals,
            set_contract_po_taxes
        )

        if not any(
            r.get("blanket_order")
            for r in self.get("items") or []
        ):
            return super().calculate_taxes_and_totals()

        apply_blanket_order_item_tax(self)
        set_contract_po_taxes(self)

        calculate_contract_taxes_and_totals(self)

@frappe.whitelist()
def make_vendor_contract(source_name, target_doc=None):
	from .vendor_sq_comparison import requires_comparison
	from oerp_custom.overrides.material_request_contract import make_vendor_contract as original

	reject_variation_mr(source_name)

	if requires_comparison(source_name):
		frappe.throw(_("Create the Vendor Contract from the submitted SQ Comparison."))

	validate_original_contract_duplicate(source_name)

	if cv.managed(source_name, True):
		frappe.throw(_("Use Create Contract Variation for this Material Request."))

	return original(source_name, target_doc)


@frappe.whitelist()
def make_blanket_order(source_name,target_doc=None):
    manual_bo_allowed(source_name)
    from oerp_custom.overrides.vendor_contract import make_blanket_order as original
    return original(source_name,target_doc)


@frappe.whitelist()
def get_vendor_contract_details(vendor_contract):
    manual_bo_allowed(vendor_contract)
    from oerp_custom.overrides.vendor_contract import get_vendor_contract_details as original
    return original(vendor_contract)


@frappe.whitelist()
def make_purchase_order_from_blanket_order_old(source_name):
    state=frappe.db.get_value('Blanket Order',source_name,['custom_is_superseded','docstatus',cv.BO_LINK],as_dict=True)
    if not state or state.docstatus!=1 or state.custom_is_superseded:
        frappe.throw(_('Use a submitted, non-superseded Blanket Order.'))
    contract=state.get(cv.BO_LINK)
    if contract and frappe.db.get_value('Vendor Contract',contract,'custom_contract_status')=='Superseded':
        frappe.throw(_('Vendor Contract has been superseded.'))
    if cv.managed(cv.root_for_contract(contract)):
        bo=frappe.get_doc('Blanket Order',source_name)
        bo.check_permission('read')
        if not any(flt(r.qty)-flt(r.ordered_qty)>cv.EPS for r in bo.items):
            frappe.throw(_('There is no remaining purchasing entitlement.'))
    from oerp_custom.overrides.purchase_order import make_purchase_order_from_blanket_order as original
    target=original(source_name)
    if target.doctype=='Purchase Order' and contract:
        for row in target.items:
            row.custom_vendor_contract=contract
    return target


@frappe.whitelist()
def make_purchase_order_from_blanket_order(source_name):
    state = frappe.db.get_value(
        "Blanket Order",
        source_name,
        [
            "custom_is_superseded",
            "docstatus",
            cv.BO_LINK
        ],
        as_dict=True
    )

    if (
        not state
        or state.docstatus != 1
        or state.custom_is_superseded
    ):
        frappe.throw(
            _(
                "Use a submitted, non-superseded "
                "Blanket Order."
            )
        )

    contract = state.get(cv.BO_LINK)

    if contract and frappe.db.get_value(
        "Vendor Contract",
        contract,
        "custom_contract_status"
    ) == "Superseded":
        frappe.throw(
            _("Vendor Contract has been superseded.")
        )

    from oerp_custom.overrides.purchase_order import (
        make_purchase_order_from_blanket_order as original
    )

    target = original(source_name)

    if target.doctype == "Purchase Order" and contract:
        for row in target.items:
            row.custom_vendor_contract = contract

    return target

@frappe.whitelist()
def make_purchase_order(source_name,target_doc=None,args=None):
    reject_direct_purchase_mr(source_name)
    from oerp_custom.overrides.service_naming import make_purchase_order as original
    return original(source_name,target_doc=target_doc,args=args)


@frappe.whitelist()
def make_purchase_order_based_on_supplier(source_name,target_doc=None,args=None):
    reject_direct_purchase_mr(source_name)
    from erpnext.stock.doctype.material_request.material_request import make_purchase_order_based_on_supplier as original
    return original(source_name,target_doc=target_doc,args=args)


@frappe.whitelist()
def make_request_for_quotation(source_name,target_doc=None):
    reject_variation_mr(source_name)
    from erpnext.stock.doctype.material_request.material_request import make_request_for_quotation as original
    return original(source_name,target_doc)


@frappe.whitelist()
def make_supplier_quotation(source_name,target_doc=None):
    reject_variation_mr(source_name)
    from erpnext.stock.doctype.material_request.material_request import make_supplier_quotation as original
    return original(source_name,target_doc)


@frappe.whitelist()
def update_material_request_status(name,status):
    reject_variation_mr(name)
    from erpnext.stock.doctype.material_request.material_request import update_status as original
    return original(name,status)


def guard_procurement_source(doc,method=None):
    for row in doc.get('items') or []:
        reject_variation_mr(mr_for_row(row))


@frappe.whitelist()
def update_child_qty_rate_old(parent_doctype,trans_items,parent_doctype_name,child_docname='items'):
    """ERPNext v16.7.3 Update Items writes children before parent.save().
    Block this route BEFORE it writes anything when a contract variation exists.
    """
    if parent_doctype=='Purchase Order':
        doc=frappe.get_doc(parent_doctype,parent_doctype_name)
        doc.check_permission('write')
        roots=lock_po_roots(doc)
        if any(cv.managed(root,True) for root in roots) or any(
            cint(frappe.db.get_value('Blanket Order',r.blanket_order,'custom_is_superseded'))
            for r in doc.items if r.get('blanket_order')):
            frappe.throw(_('Update Items is disabled for POs in a contract variation chain. Use controlled cancellation/reissue or a further contract variation.'))
    from erpnext.controllers.accounts_controller import update_child_qty_rate as original
    return original(parent_doctype,trans_items,parent_doctype_name,child_docname)


@frappe.whitelist()
def update_child_qty_rate(
    parent_doctype,
    trans_items,
    parent_doctype_name,
    child_docname="items"
):
    if parent_doctype == "Purchase Order":
        doc = frappe.get_doc(
            parent_doctype,
            parent_doctype_name
        )

        doc.check_permission("write")

        roots = lock_po_roots(doc)

        if any(
            cv.contract_managed(bo_contract(r.get("blanket_order")) or r.get("custom_vendor_contract"), True)
            or (not r.get("blanket_order") and cv.managed(mr_for_row(r),True))
            for r in doc.items
        ) or any(
            cint(
                frappe.db.get_value(
                    "Blanket Order",
                    r.blanket_order,
                    "custom_is_superseded"
                )
            )
            for r in doc.items
            if r.get("blanket_order")
        ):
            frappe.throw(
                _(
                    "Update Items is disabled for POs in "
                    "a contract variation chain. Use controlled "
                    "cancellation/reissue or a further contract variation."
                )
            )

    from erpnext.controllers.accounts_controller import (
        update_child_qty_rate as original
    )

    if (
        parent_doctype != "Purchase Order"
        or not any(
            r.get("blanket_order")
            for r in doc.items
        )
    ):
        return original(
            parent_doctype,
            trans_items,
            parent_doctype_name,
            child_docname
        )

    from oerp_custom.overrides.blanket_order_rows import (
        document_names,
        sync_balances,
        validate_purchase_order_rows
    )

    if (
        child_docname != "items"
        or doc.docstatus != 1
    ):
        frappe.throw(
            _("Use a submitted Purchase Order and its Items table.")
        )

    incoming = frappe.parse_json(trans_items)

    previous_by_name = {
        r.name: r
        for r in doc.items
    }

    proposed = frappe.get_doc(doc.as_dict())
    proposed.set("items", [])

    seen = set()

    for entry in incoming:
        if not entry.get("item_code"):
            continue

        name = entry.get("docname")

        if (
            not name
            or name not in previous_by_name
            or name in seen
        ):
            frappe.throw(
                _(
                    "For Blanket Order POs, Update Items can "
                    "only edit or remove existing rows. "
                    "Create a new PO from the Blanket Order "
                    "to add items."
                )
            )

        seen.add(name)

        old = previous_by_name[name]

        if entry.get("item_code") != old.item_code:
            frappe.throw(
                _(
                    "The source item cannot be changed "
                    "through Update Items."
                )
            )

        row = proposed.append(
            "items",
            old.as_dict()
        )

        for key in (
            "qty",
            "rate",
            "uom",
            "conversion_factor"
        ):
            if key in entry:
                row.set(key, entry[key])

        row.stock_qty = (
            flt(row.qty)
            * flt(row.conversion_factor)
        )

    validate_purchase_order_rows(
        proposed,
        previous=doc
    )

    affected = document_names(doc)

    result = original(
        parent_doctype,
        trans_items,
        parent_doctype_name,
        child_docname
    )

    sync_balances(affected)

    return result

