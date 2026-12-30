from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from .contract_variation_rows import (
    blanket_contract_rows, contract_lineage, contract_rows, source_mr_row, variation_rows,
)

TYPES = ('Date Variation', 'Item Variation', 'Date and Item Variation')
BO_LINK = 'custom_vendor_contract'
EPS = 0.000001


def enabled():
    return bool(cint(frappe.conf.get('contract_variations_enabled')))


def require_enabled():
    if not enabled():
        frappe.throw(_('Contract Variations are not enabled on this site.'))


def lock_chain(root):
    if not root or not frappe.db.sql(
        'SELECT name FROM `tabMaterial Request` WHERE name=%s AND docstatus=1 FOR UPDATE', (root,)
    ):
        frappe.throw(_('Original submitted Material Request not found.'))


def root_of(mr):
    return mr.get('custom_original_material_request') or mr.name


def root_for_contract(name):
    if not name:
        return None
    row = frappe.db.get_value('Vendor Contract', name,
                              ['material_request', 'custom_original_vendor_contract'], as_dict=True)
    if not row:
        return None
    return (frappe.db.get_value('Vendor Contract', row.custom_original_vendor_contract, 'material_request')
            if row.custom_original_vendor_contract else row.material_request)


def managed(root, lock=False, original_contract=None):
    if not root:
        return False
    return bool(frappe.db.sql('''SELECT name FROM `tabMaterial Request`
        WHERE custom_original_material_request=%s AND custom_is_contract_variation=1
        AND docstatus<2''' + (' AND custom_original_vendor_contract=%s' if original_contract else '')
        + ' LIMIT 1' + (' FOR UPDATE' if lock else ''), (root, original_contract) if original_contract else (root,)))


def original_contract_of(name):
    if name:
        return frappe.db.get_value('Vendor Contract', name, 'custom_original_vendor_contract') or name


def contract_managed(name, lock=False):
    return bool(name and managed(root_for_contract(name), lock, original_contract_of(name)))


def only(rows, label, optional=False):
    if len(rows) > 1 or (not rows and not optional):
        frappe.throw(_('Expected exactly one {0}; found {1}.').format(label, len(rows)))
    return rows[0] if rows else None


def context(root, lock=False, original_contract=None):
    suffix = ' FOR UPDATE' if lock else ''
    original = only(frappe.db.sql('''SELECT name FROM `tabVendor Contract`
        WHERE material_request=%s AND docstatus=1
        AND COALESCE(custom_is_variation_contract,0)=0'''
        + (' AND name=%s' if original_contract else '') + suffix,
        (root, original_contract) if original_contract else (root,), pluck=True),
        'original Vendor Contract')
    contracts = frappe.db.sql('''SELECT name, custom_contract_status FROM `tabVendor Contract`
        WHERE docstatus=1 AND (name=%s OR custom_original_vendor_contract=%s)''' + suffix,
        (original, original), as_dict=True)
    active = only([r.name for r in contracts if r.custom_contract_status != 'Superseded'], 'active Vendor Contract')
    names = tuple(r.name for r in contracts)
    orders = frappe.db.sql('''SELECT name, custom_vendor_contract, custom_is_superseded, docstatus
        FROM `tabBlanket Order` WHERE docstatus<2 AND custom_vendor_contract IN %s''' + suffix,
        (names,), as_dict=True)
    if any(r.docstatus == 0 for r in orders):
        frappe.throw(_('A draft Blanket Order exists in this contract chain. Resolve it first.'))
    bo = only([r.name for r in orders if r.custom_vendor_contract == active and not cint(r.custom_is_superseded)],
              'active Blanket Order', optional=True)
    if any(r.custom_vendor_contract != active and not cint(r.custom_is_superseded) for r in orders):
        frappe.throw(_('A historical Blanket Order is not marked superseded.'))
    latest = frappe.db.sql('''SELECT name, custom_variation_number FROM `tabMaterial Request`
        WHERE custom_original_material_request=%s AND custom_original_vendor_contract=%s
        AND docstatus=1 AND custom_variation_applied=1
        ORDER BY custom_variation_number DESC LIMIT 1''' + suffix, (root, original), as_dict=True)
    original_bo = frappe.db.sql('''SELECT name FROM `tabBlanket Order` WHERE custom_vendor_contract=%s
        AND docstatus=1 ORDER BY creation, name LIMIT 1''' + suffix, (original,), pluck=True)
    return frappe._dict(root=root, original=original, active=active, bo=bo, contracts=names,
        original_bo=original_bo[0] if original_bo else None, orders=[r.name for r in orders],
        previous_mr=latest[0].name if latest else root,
        number=cint(latest[0].custom_variation_number)+1 if latest else 1)


def pending(root, exclude='', original_contract=None):
    rows = frappe.db.sql('''SELECT name FROM `tabMaterial Request` WHERE
        custom_original_material_request=%s AND custom_is_contract_variation=1
        AND docstatus<2 AND COALESCE(custom_variation_applied,0)=0 AND name!=%s'''
        + (' AND custom_original_vendor_contract=%s' if original_contract else '') + ' FOR UPDATE',
        (root, exclude or '', original_contract) if original_contract else (root, exclude or ''))
    if rows:
        frappe.throw(_('Contract Variation {0} is already pending.').format(rows[0][0]))


def commitments(ctx, lock=False):
    """Track submitted PO commitments by exact contract and Blanket Order child rows."""
    from oerp_custom.overrides.blanket_order_rows import resolve_row

    totals = defaultdict(lambda: frappe._dict(qty=0.0, value=0.0, uom=None, currency=None))
    by_bo = defaultdict(float)
    if not ctx.orders:
        return totals, by_bo

    contracts, lineages = contract_lineage(ctx, lock)
    active_rows = {origin: name for name, origin in lineages[ctx.active].items()}
    bo_rows = []
    row_keys = {}
    for name in ctx.orders:
        bo = frappe.get_doc("Blanket Order", name, for_update=lock)
        contract_name = bo.get(BO_LINK)
        if contract_name not in contracts:
            frappe.throw(_("Blanket Order {0} has an invalid contract reference.").format(name))
        for contract_item, row in blanket_contract_rows(bo, contracts[contract_name]).items():
            origin = lineages[contract_name][contract_item]
            row_keys[row.name] = active_rows.get(origin, origin)
            bo_rows.append(row)

    rows = frappe.db.sql("""
        SELECT i.name, i.idx, i.item_code, i.qty, i.stock_qty, i.conversion_factor,
            i.net_amount, i.uom, i.stock_uom, p.currency, i.blanket_order,
            i.custom_blanket_order_item, i.custom_reg_no
        FROM `tabPurchase Order Item` i
        JOIN `tabPurchase Order` p ON p.name = i.parent
        WHERE p.docstatus = 1 AND i.blanket_order IN %s
        """ + (" FOR UPDATE" if lock else ""), (tuple(ctx.orders),), as_dict=True)
    for row in rows:
        if (row.uom != row.stock_uom or abs(flt(row.conversion_factor) - 1) > EPS
                or abs(flt(row.stock_qty) - flt(row.qty)) > EPS or flt(row.qty) < 0):
            frappe.throw(_("Inconsistent ordered quantity or UOM for PO item {0}.").format(row.name))
        source = resolve_row(row, bo_rows)
        if row.get("custom_reg_no") and source.get("custom_reg_no") and row.custom_reg_no != source.custom_reg_no:
            frappe.throw(_("PO item {0} has a conflicting registration number.").format(row.name))
        total = totals[row_keys[source.name]]
        if (total.uom and total.uom != row.uom) or (total.currency and total.currency != row.currency):
            frappe.throw(_("Mixed UOM or currency for PO item {0}.").format(row.name))
        total.qty += flt(row.stock_qty)
        total.value += flt(row.net_amount)
        total.uom, total.currency = row.uom, row.currency
        by_bo[source.name] += flt(row.stock_qty)
    return totals, by_bo


def check_read(ctx):
    for dt, name in [('Material Request',ctx.root), ('Vendor Contract',ctx.original),
                     ('Vendor Contract',ctx.active), ('Blanket Order',ctx.bo)]:
        if name:
            frappe.get_doc(dt,name).check_permission('read')


def check_untracked_commitments(ctx):
    rows = frappe.db.sql('''SELECT p.name, i.blanket_order, i.custom_vendor_contract FROM `tabPurchase Order Item` i
        JOIN `tabPurchase Order` p ON p.name=i.parent
        LEFT JOIN `tabMaterial Request Item` mri ON mri.name=i.material_request_item
        WHERE p.docstatus=1 AND (i.custom_vendor_contract IN %s OR i.material_request=%s OR mri.parent=%s)
        FOR UPDATE''', (ctx.contracts, ctx.root, ctx.root), as_dict=True)
    for r in rows:
        if r.blanket_order not in ctx.orders:
            other = frappe.db.get_value('Blanket Order', r.blanket_order, BO_LINK) if r.blanket_order else None
            if other and r.custom_vendor_contract not in ctx.contracts and root_for_contract(other) == ctx.root and original_contract_of(other) != ctx.original:
                continue
            frappe.throw(_('PO {0} is linked to this contract/MR without a matching Blanket Order. Reconcile it before varying.').format(r.name))


def get_contract_currency(items):
    currencies = {r.currency for r in items.values()}
    if len(currencies)!=1 or not next(iter(currencies),None):
        frappe.throw(_('A single, explicit contract currency is required.'))
    return next(iter(currencies))


def contract_value(vc):
    if vc.get('custom_is_variation_contract'):
        return flt(vc.contract_value)
    return flt(sum(flt(r.qty)*flt(r.rate) for r in vc.vendor_contract_items_table), vc.precision('contract_value'))


def validate_chain(ctx, original_mr, vc):
    from oerp_custom.overrides.material_request_contract import mr_contract_type
    original = frappe.get_doc('Vendor Contract',ctx.original,for_update=True)
    if original_mr.docstatus!=1 or original_mr.material_request_type!='Purchase':
        frappe.throw(_('The original request must be a submitted Purchase Material Request.'))
    company=original_mr.company
    if not vc.contract_no or not vc.vendor or not company or (vc.get('company') and vc.company!=company):
        frappe.throw(_('Contract number, vendor and matching company are required.'))
    # Older submitted contracts can predate the mandatory Company field.
    if (vc.vendor,vc.get('company') or company,vc.contract_no)!=(original.vendor,original.get('company') or company,original.contract_no):
        frappe.throw(_('Contract chain has inconsistent supplier, company or contract number.'))
    if vc.service_type not in ('Material','Service','Hiring','Assets') or mr_contract_type(original_mr)!=vc.service_type:
        frappe.throw(_('Original Material Request type must match the Vendor Contract type.'))
    old = contract_rows(vc)
    currency = get_contract_currency(old)
    for r in old.values():
        code = r.item
        if not r.uom or r.uom!=frappe.db.get_value('Item',code,'stock_uom'):
            frappe.throw(_('Contract item {0} must use stock UOM in this release.').format(code))
        if flt(r.qty)<=0 or flt(r.rate)<0:
            frappe.throw(_('Invalid existing contract quantity or rate for {0}.').format(code))
    for name in ctx.orders:
        b = frappe.get_doc('Blanket Order', name, for_update=True)
        if b.blanket_order_type!='Purchasing' or b.supplier!=vc.vendor or b.company!=company:
            frappe.throw(_('Blanket Order {0} does not match the contract supplier/company.').format(name))
        if b.meta.has_field('vendor_contract') and b.get('vendor_contract') and b.vendor_contract!=b.get(BO_LINK):
            frappe.throw(_('Blanket Order {0} has conflicting contract link fields.').format(name))
    if not vc.contract_start_date or not vc.contract_end_date:
        frappe.throw(_('Existing contract dates must be populated.'))
    return old,currency


def validate_active_entitlement(ctx,old,ordered,by_bo):
    """Fail closed if source data is inconsistent. Never transfer phantom balances."""
    active = frappe.get_doc('Blanket Order',ctx.bo,for_update=True) if ctx.bo else None
    vc = frappe.get_doc('Vendor Contract', ctx.active, for_update=True)
    rows = blanket_contract_rows(active, vc) if active else {}
    for key,x in ordered.items():
        if x.qty>EPS and key not in old:
            frappe.throw(_('Historical ordered item {0} is missing from active contract.').format(key))
    for key,r in old.items():
        code = f'{r.item} / {r.name}'
        x = ordered[key]
        if x.uom and x.uom!=r.uom or x.currency and x.currency!=r.currency:
            frappe.throw(_('Historical order currency/UOM differs for {0}.').format(code))
        current = rows.get(key)
        remaining = flt(r.qty)-x.qty
        actual_active = by_bo[current.name] if current else 0
        if remaining < -EPS:
            frappe.throw(_('Contract quantity is below committed quantity for {0}.').format(code))
        if current:
            if abs(flt(current.ordered_qty)-actual_active)>EPS:
                frappe.throw(_('Stored ordered quantity and submitted POs differ on {0}, item {1}. Reconcile closed or amended POs first.').format(ctx.bo,code))
            if abs(flt(current.qty)-actual_active-remaining)>EPS or abs(flt(current.rate)-flt(r.rate))>EPS:
                frappe.throw(_('Active Blanket Order balance/rate differs from contract for {0}.').format(code))
        elif remaining>EPS:
            frappe.throw(_('No active Blanket Order entitlement found for outstanding item {0}.').format(code))
    if set(rows)-set(old):
        frappe.throw(_('Active Blanket Order contains items not present in the active contract.'))


@frappe.whitelist()
def get_contract_variation_context(material_request, original_vendor_contract=None):
    mr=frappe.get_doc('Material Request',material_request)
    mr.check_permission('read')
    if not enabled() or mr.docstatus!=1:
        return None
    root=root_of(mr)
    selected=mr.get('custom_original_vendor_contract') or original_vendor_contract
    originals=frappe.db.sql('''SELECT name FROM `tabVendor Contract` WHERE material_request=%s
        AND docstatus=1 AND COALESCE(custom_is_variation_contract,0)=0''',(root,),pluck=True)
    if selected and selected not in originals:
        frappe.throw(_('Selected Vendor Contract does not belong to this Material Request.'))
    options=[]
    for original in originals:
        if selected and selected!=original:
            continue
        if not frappe.has_permission('Vendor Contract','read',original):
            continue
        # Existing workflow requires the original contract to allow variation.
        if not cint(frappe.db.get_value('Vendor Contract',original,'custom_variation_allowed')):
            continue
        ctx=context(root,original_contract=original)
        if any(name and not frappe.has_permission(dt,'read',name) for dt,name in
               [('Vendor Contract',ctx.active),('Blanket Order',ctx.bo)]):
            continue
        vc=frappe.get_doc('Vendor Contract',ctx.active)
        if not cint(vc.get('custom_variation_allowed')):
            continue
        options.append(dict(original_material_request=root,original_vendor_contract=ctx.original,
            active_vendor_contract=ctx.active,active_blanket_order=ctx.bo,contract_no=vc.contract_no,
            vendor=vc.vendor,contract_start_date=vc.contract_start_date,contract_end_date=vc.contract_end_date,
            next_variation_number=ctx.number,contract_type=vc.service_type))
    if len(options)==1:
        return options[0]
    return dict(contracts=options) if options else None


@frappe.whitelist(methods=['POST'])
def create_variation_material_request(material_request,variation_type,variation_reason,
                                      revised_start_date=None,revised_end_date=None,original_vendor_contract=None):
    require_enabled()
    if variation_type not in TYPES or not (variation_reason or '').strip():
        frappe.throw(_('Variation type and reason are required.'))
    source=frappe.get_doc('Material Request',material_request)
    source.check_permission('read')
    if source.docstatus!=1 or (source.get('custom_is_contract_variation') and not source.get('custom_variation_applied')):
        frappe.throw(_('Use the original or an applied, submitted Variation MR.'))
    root=root_of(source)
    lock_chain(root)
    selected=source.get('custom_original_vendor_contract') or original_vendor_contract
    ctx=context(root,True,selected)
    pending(root,original_contract=ctx.original)
    check_read(ctx)
    original=frappe.get_doc('Material Request',root,for_update=True)
    vc=frappe.get_doc('Vendor Contract',ctx.active,for_update=True)
    old,currency=validate_chain(ctx,original,vc)
    check_untracked_commitments(ctx)
    ordered,by_bo=commitments(ctx,True)
    validate_active_entitlement(ctx,old,ordered,by_bo)
    mr=frappe.new_doc('Material Request')
    for key in ('company','material_request_type','naming_series','capital_id','letter_head',
                'custom_by_material_','custom_by_service_','custom_by_hiring_','custom_by_assets_',
                'custom_service_type','on_demand_purchase','buying_price_list','priority','custom_priority','set_warehouse'):
        if mr.meta.has_field(key):
            mr.set(key,original.get(key))
    mr.update(dict(transaction_date=today(),schedule_date=today(),
        title=f'Contract Variation {ctx.number} - {vc.contract_no}',custom_is_contract_variation=1,
        custom_variation_type=variation_type,custom_original_material_request=root,
        custom_previous_material_request=ctx.previous_mr,custom_original_vendor_contract=ctx.original,
        custom_previous_vendor_contract=ctx.active,custom_previous_blanket_order=ctx.bo,
        custom_variation_number=ctx.number,custom_previous_start_date=vc.contract_start_date,
        custom_previous_end_date=vc.contract_end_date,custom_revised_start_date=revised_start_date or vc.contract_start_date,
        custom_revised_end_date=revised_end_date or vc.contract_end_date,custom_variation_reason=variation_reason,
        custom_contract_number=vc.contract_no,custom_variation_currency=currency))
    source_mr=frappe.get_doc('Material Request',vc.material_request,for_update=True)
    for key,r in old.items():
        code=r.item
        old_mr_row=source_mr_row(r,source_mr)
        row=dict(item_code=code,item_name=r.item_name,description=r.item_description,uom=r.uom,
                 stock_uom=r.uom,conversion_factor=1,qty=r.qty,stock_qty=r.qty,rate=r.rate,
                 price_list_rate=r.rate,amount=flt(r.qty)*flt(r.rate),schedule_date=mr.schedule_date,
                 warehouse=(old_mr_row.warehouse if old_mr_row else mr.get('set_warehouse')),
                 custom_previous_contract_qty=r.qty,custom_previous_contract_rate=r.rate,
                 custom_revised_contract_rate=r.rate,custom_cumulative_ordered_qty=ordered[key].qty,
                 custom_cumulative_ordered_value=ordered[key].value,
                 custom_outstanding_contract_qty=flt(r.qty)-ordered[key].qty,
                 custom_variation_action='No Change',custom_previous_contract_item=r.name,
                 custom_contract_currency=currency,custom_contract_item_tax_template=r.item_tax_template,
                 custom_contract_reg_no=r.get('reg_no'))
        if old_mr_row:
            for key in ('cost_center','expense_account','project'):
                if old_mr_row.get(key): row[key]=old_mr_row.get(key)
        if r.get('custom_cost_center'):
            row['cost_center']=r.custom_cost_center
        mr.append('items',row)
    mr.flags.contract_variation_generated=True
    mr.insert()  # normal create permission and workflow apply
    return mr.name


def validate_mr_identity(doc,method=None):
    before=doc.get_doc_before_save()
    old_flag=cint(before.get('custom_is_contract_variation')) if before else 0
    new_flag=cint(doc.get('custom_is_contract_variation'))
    if old_flag!=new_flag and (before or not doc.flags.contract_variation_generated):
        frappe.throw(_('Use Create Contract Variation; the variation flag cannot be edited.'))
    if not new_flag:
        return
    if not before and not doc.flags.contract_variation_generated:
        frappe.throw(_('Create variations through the Contract Variation button.'))
    if before:
        for key in ('custom_original_material_request','custom_previous_material_request',
                    'custom_original_vendor_contract','custom_previous_vendor_contract',
                    'custom_previous_blanket_order','custom_variation_number','custom_variation_applied',
                    'custom_resulting_vendor_contract','custom_resulting_blanket_order'):
            if (doc.get(key) or None)!=(before.get(key) or None):
                frappe.throw(_('Variation reference field {0} cannot be changed.').format(key))
    if doc.get('custom_variation_applied') or doc.get('custom_resulting_vendor_contract') or doc.get('custom_resulting_blanket_order'):
        frappe.throw(_('Result fields can only be set by the variation engine.'))


def validate_contract_variation(doc,method=None,strict=True):
    if not cint(doc.get('custom_is_contract_variation')):
        return None
    require_enabled()
    root=doc.custom_original_material_request
    if not root or root==doc.name:
        frappe.throw(_('Invalid original Material Request.'))
    lock_chain(root)
    ctx=context(root,True,doc.custom_original_vendor_contract)
    pending(root,doc.name,ctx.original)
    if (doc.custom_previous_material_request,doc.custom_previous_vendor_contract,
        doc.custom_previous_blanket_order or None,doc.custom_original_vendor_contract)!=(
            ctx.previous_mr,ctx.active,ctx.bo or None,ctx.original):
        frappe.throw(_('Contract changed; recreate this variation.'))
    if doc.custom_variation_type not in TYPES or not (doc.custom_variation_reason or '').strip():
        frappe.throw(_('Variation type and reason required.'))
    original=frappe.get_doc('Material Request',root,for_update=True)
    vc=frappe.get_doc('Vendor Contract',ctx.active,for_update=True)
    old,currency=validate_chain(ctx,original,vc)
    from oerp_custom.overrides.material_request_contract import mr_contract_type
    from oerp_custom.overrides.vendor_contract import items_not_allowed
    if doc.company!=original.company or doc.material_request_type!='Purchase' or mr_contract_type(doc)!=vc.service_type:
        frappe.throw(_('Company, MR purchase type and contract type cannot be changed in a variation.'))
    if (doc.get('custom_service_type') or '')!=(original.get('custom_service_type') or ''):
        frappe.throw(_('MR service subcategory cannot change in a contract variation.'))
    if doc.get('work_order') or doc.get('job_card') or any(r.get('sales_order') or r.get('production_plan') or r.get('material_request_plan_item') for r in doc.items):
        frappe.throw(_('A Variation MR cannot be linked to separate planning or sales demand.'))
    if not doc.custom_revised_start_date or not doc.custom_revised_end_date:
        frappe.throw(_('Both contract dates are required.'))
    start,end=getdate(doc.custom_revised_start_date),getdate(doc.custom_revised_end_date)
    if start>end:
        frappe.throw(_('Invalid contract dates.'))
    date_changed=(start,end)!=(getdate(vc.contract_start_date),getdate(vc.contract_end_date))
    if date_changed and doc.custom_variation_type==TYPES[1]:
        frappe.throw(_('Use Date and Item Variation to change dates and items.'))
    if date_changed and ctx.bo:
        outside=frappe.db.sql('''SELECT p.name FROM `tabPurchase Order` p JOIN `tabPurchase Order Item` i ON i.parent=p.name
            WHERE p.docstatus=1 AND i.blanket_order=%s AND (p.transaction_date<%s OR p.transaction_date>%s)
            LIMIT 1 FOR UPDATE''',(ctx.bo,start,end))
        if outside:
            frappe.throw(_('Revised dates exclude existing PO {0}.').format(outside[0][0]))
    check_untracked_commitments(ctx)
    ordered,by_bo=commitments(ctx,True)
    validate_active_entitlement(ctx,old,ordered,by_bo)
    new=variation_rows(doc,old)
    bad=items_not_allowed(vc.service_type,list({r.item_code for r in new.values()}))
    if bad:
        frappe.throw(_('Items do not fit the contract type: {0}.').format(', '.join(bad)))
    changed=set(old)!=set(new)
    committed=outstanding=0.0
    for key,x in ordered.items():
        if x.qty>EPS and key not in new:
            frappe.throw(_('Retain ordered contract row {0} at least at its committed quantity.').format(key))
    for key,r in new.items():
        code=r.item_code
        o=old.get(key)
        x=ordered[key]
        q,rate=flt(r.qty),flt(r.custom_revised_contract_rate)
        if q<=0 or rate<0 or q+EPS<x.qty:
            frappe.throw(_('Invalid revised quantity/rate for {0}; already committed quantity is {1}.').format(code,x.qty))
        if r.uom!=frappe.db.get_value('Item',code,'stock_uom') or abs(flt(r.conversion_factor)-1)>EPS:
            frappe.throw(_('Item {0} must use stock UOM with conversion factor 1.').format(code))
        if (o and r.uom!=o.uom) or (x.uom and r.uom!=x.uom):
            frappe.throw(_('UOM changes are not supported for {0}.').format(code))
        if r.custom_contract_currency and r.custom_contract_currency!=currency:
            frappe.throw(_('Contract currency cannot change for {0}.').format(code))
        if x.currency and x.currency!=currency:
            frappe.throw(_('Historical PO currency differs for {0}.').format(code))
        r.custom_contract_currency=currency
        if vc.service_type=='Hiring' and not (r.custom_contract_reg_no or '').strip():
            frappe.throw(_('Reg No is mandatory for Hiring item {0}.').format(code))
        oq,orr=(flt(o.qty),flt(o.rate)) if o else (0.0,0.0)
        qc,rc=abs(q-oq)>EPS,abs(rate-orr)>EPS
        tc=bool(o and ((r.custom_contract_item_tax_template or '')!=(o.item_tax_template or '')
                       or (r.custom_contract_reg_no or '')!=(o.get('reg_no') or '')))
        action=('Additional Item' if not o else 'Quantity and Rate Variation' if qc and rc else
                'Quantity Variation' if qc else 'Rate Variation' if rc else 'Commercial Variation' if tc else 'No Change')
        changed=changed or action!='No Change'
        remaining=max(q-x.qty,0)
        row_outstanding=remaining*rate
        r.update(dict(custom_previous_contract_qty=oq,custom_previous_contract_rate=orr,
            custom_cumulative_ordered_qty=x.qty,custom_cumulative_ordered_value=x.value,
            custom_variation_qty=q-oq,custom_outstanding_contract_qty=remaining,
            custom_variation_action=action,custom_previous_contract_item=o.name if o else None,
            custom_revised_line_value=x.value+row_outstanding))
        committed+=x.value
        outstanding+=row_outstanding
    if doc.custom_variation_type==TYPES[0] and changed:
        frappe.throw(_('Items and rates cannot change in a Date Variation.'))
    if strict and doc.custom_variation_type==TYPES[0] and not date_changed:
        frappe.throw(_('No contract date changes found.'))
    if strict and doc.custom_variation_type!=TYPES[0] and not changed:
        frappe.throw(_('No commercial changes found.'))
    if strict and doc.custom_variation_type==TYPES[2] and not date_changed:
        frappe.throw(_('Use Item Variation if dates are unchanged.'))
    doc.update(dict(custom_variation_number=ctx.number,custom_contract_number=vc.contract_no,
        custom_variation_currency=currency,custom_previous_start_date=vc.contract_start_date,
        custom_previous_end_date=vc.contract_end_date,custom_previous_contract_value=contract_value(vc),
        custom_committed_value=committed,custom_outstanding_value=outstanding,
        custom_revised_contract_value=committed+outstanding,
        custom_net_variation_value=committed+outstanding-contract_value(vc)))
    if doc.custom_variation_type==TYPES[0]:
        # Date-only approval does not reprice or alter the active contract's recorded value.
        doc.custom_revised_contract_value=contract_value(vc)
        doc.custom_net_variation_value=0
    return ctx,ordered,by_bo


def validate_variation_draft(doc,method=None):
    validate_mr_identity(doc)
    if doc.get('custom_is_contract_variation'):
        validate_contract_variation(doc,strict=False)


def before_submit_variation(doc,method=None):
    if not doc.get('custom_is_contract_variation'):
        return
    if doc.workflow_state!='Second Approved':
        frappe.throw(_('Contract Variation requires Second Approved workflow state.'))
    validate_contract_variation(doc)
    # ERPNext v16.7.3 get_indented_qty and budget demand queries both exclude Stopped MRs.
    # The workflow remains Second Approved and docstatus=1. This is not a cancelled MR.
    doc.status='Stopped'


def apply_date_variation(doc,ctx):
    vc=frappe.get_doc('Vendor Contract',ctx.active,for_update=True)
    vc.db_set({'contract_start_date':doc.custom_revised_start_date,'contract_end_date':doc.custom_revised_end_date})
    vc.add_comment('Info',f'Dates revised by {doc.name}: {doc.custom_previous_start_date} – {doc.custom_previous_end_date} to {doc.custom_revised_start_date} – {doc.custom_revised_end_date}')
    if ctx.bo:
        bo=frappe.get_doc('Blanket Order',ctx.bo,for_update=True)
        bo.db_set({'from_date':doc.custom_revised_start_date,'to_date':doc.custom_revised_end_date})
        bo.add_comment('Info',f'Dates revised by {doc.name}.')
    return vc.name,ctx.bo


def create_variation_vendor_contract(doc, ctx, ordered):
	"""Generate the revised contract using the approved Variation MR."""
	doc = frappe.get_doc("Material Request", doc.name, for_update=True)
	previous = frappe.get_doc("Vendor Contract", ctx.active, for_update=True)
	vc = frappe.copy_doc(previous)
	vc.docstatus = 0
	vc.amended_from = None
	vc.update({
		"company": doc.company,
		"material_request": doc.name,
		"contract_no": previous.contract_no,
		"contract_start_date": doc.custom_revised_start_date,
		"contract_end_date": doc.custom_revised_end_date,
		"custom_is_variation_contract": 1,
		"custom_original_vendor_contract": ctx.original,
		"custom_previous_vendor_contract": ctx.active,
		"custom_variation_material_request": doc.name,
		"custom_variation_number": ctx.number,
		"custom_contract_status": "Active",
		"custom_superseded_by": None,
		"custom_contract_currency": doc.custom_variation_currency,
		"vat_applicable": int(any(r.custom_contract_item_tax_template for r in doc.items)),
	})

	# Keep the original quotation for traceability, not as the revised price source.
	if vc.meta.has_field("custom_supplier_quotation"):
		vc.custom_supplier_quotation = previous.get("custom_supplier_quotation")

	if vc.meta.has_field("custom_request_for_quotation"):
		vc.custom_request_for_quotation = previous.get("custom_request_for_quotation")

	previous_rows = {row.name: row for row in previous.vendor_contract_items_table}
	vc.set("vendor_contract_items_table", [])

	for row in doc.items:
		old_row = previous_rows.get(row.custom_previous_contract_item)
		committed = ordered[old_row.name if old_row else None]
		qty = flt(row.qty)
		rate = flt(row.custom_revised_contract_rate)
		ordered_qty = flt(row.custom_cumulative_ordered_qty)
		ordered_value = flt(row.custom_cumulative_ordered_value)

		if abs(ordered_qty - flt(committed.qty)) > EPS or flt(
			ordered_value, row.precision("custom_cumulative_ordered_value")
		) != flt(committed.value, row.precision("custom_cumulative_ordered_value")):
			frappe.throw(
				_("Committed quantity or value changed for item {0}. Revalidate the Variation MR.").format(
					row.item_code
				)
			)

		outstanding_qty = max(qty - ordered_qty, 0)
		outstanding_value = outstanding_qty * rate
		new_row = vc.append("vendor_contract_items_table", {
			"item": row.item_code,
			"item_name": row.item_name,
			"item_description": row.description,
			"uom": row.uom,
			"qty": qty,
			"rate": rate,
			"currency": row.custom_contract_currency,
			"item_tax_template": row.custom_contract_item_tax_template,
			"reg_no": row.custom_contract_reg_no,
			"price_basis": (old_row.get("price_basis") if old_row else None) or "Fixed",
			"custom_previously_ordered_qty": ordered_qty,
			"custom_previously_ordered_value": ordered_value,
			"custom_outstanding_qty": outstanding_qty,
			"custom_outstanding_value": outstanding_value,
			"custom_revised_total_value": ordered_value + outstanding_value,
		})

		if new_row.meta.has_field("custom_supplier_quotation_item"):
			new_row.custom_supplier_quotation_item = (
				old_row.get("custom_supplier_quotation_item") if old_row else None
			)
		new_row.custom_material_request_item = row.name
		new_row.custom_cost_center = row.get("cost_center") or (
			old_row.get("custom_cost_center") if old_row else None
		)

	vc.custom_previously_ordered_value = doc.custom_committed_value
	vc.custom_outstanding_contract_value = doc.custom_outstanding_value
	vc.contract_value = flt(doc.custom_revised_contract_value, vc.precision("contract_value"))
	vc.custom_net_variation_value = doc.custom_net_variation_value

	vc.flags.contract_variation_generated = True
	vc.insert(ignore_permissions=True)
	vc.flags.ignore_permissions = True
	vc.submit()

	if flt(vc.contract_value, vc.precision("contract_value")) != flt(
		doc.custom_revised_contract_value, vc.precision("contract_value")
	):
		frappe.throw(_("Another Vendor Contract hook overwrote the approved Variation MR value."))

	if frappe.db.exists("Blanket Order", {BO_LINK: vc.name, "docstatus": ["<", 2]}):
		frappe.throw(_("Existing Vendor Contract submit hook created an unexpected Blanket Order."))
	return vc


def close_previous_blanket_order(ctx,by_bo):
    if not ctx.bo:
        return
    bo=frappe.get_doc('Blanket Order',ctx.bo,for_update=True)
    for r in bo.items:
        code = f'{r.item_code} / {r.name}'
        actual=by_bo[r.name]
        if abs(actual-flt(r.ordered_qty))>EPS or actual>flt(r.qty)+EPS:
            frappe.throw(_('Blanket Order ordered quantity mismatch for {0}.').format(code))
        frappe.db.set_value('Blanket Order Item',r.name,dict(custom_qty_before_variation=r.qty,
            custom_transferred_qty=max(flt(r.qty)-actual,0),qty=actual))
    bo.db_set('custom_is_superseded',1)
    bo.add_comment('Info','Superseded by contract variation; original quantities and ordered commitments retained in audit fields.')


def create_variation_blanket_order(doc,ctx,vc):
    """Use the uploaded mapper's field mappings and existing BO validations/naming.

    The standard mapper requires Create permission on BO. An approved MR is
    the authorization for this INTERNAL system action, so only this mapping
    uses ignore_permissions=True; no public endpoint exposes it.
    """
    from frappe.model.mapper import get_mapped_doc
    from .vendor_sq_comparison import copy_header, copy_bo_row
    from oerp_custom.overrides.vendor_contract import (BO_VENDOR_CONTRACT_FIELD,BO_SERVICE_TYPE_FIELD,
        BO_HOURS_FIELD,BO_ITEM_REG_NO_FIELD)
    if not any(flt(r.custom_outstanding_qty)>EPS for r in vc.vendor_contract_items_table):
        return None
    previous=frappe.get_doc('Blanket Order',ctx.bo,for_update=True) if ctx.bo else None
    previous_vc=frappe.get_doc('Vendor Contract',ctx.active,for_update=True)
    old=blanket_contract_rows(previous,previous_vc) if previous else {}
    approved_rows={row.name:row for row in doc.items}
    def header(source,target):
        target.blanket_order_type='Purchasing'
        target.set(BO_VENDOR_CONTRACT_FIELD,source.name)
        if target.meta.has_field('vendor_contract'):
            target.vendor_contract=source.name
        if target.meta.has_field('service_type'):
            target.service_type=source.service_type
        target.company=doc.company
        copy_header(source,target)
        target.update(dict(custom_is_variation=1,custom_original_blanket_order=ctx.original_bo,
            custom_previous_blanket_order=ctx.bo,custom_variation_material_request=doc.name,
            custom_variation_number=ctx.number,custom_is_superseded=0,custom_superseded_by=None))
    def child(source,target,parent):
        copy_bo_row(source,target,parent)
        target.qty=source.custom_outstanding_qty
        target.ordered_qty=0
        if target.meta.has_field('custom_ordered_value'):
            target.custom_ordered_value=0
        approved=approved_rows[source.custom_material_request_item]
        prior=old.get(approved.custom_previous_contract_item)
        target.custom_previous_blanket_order_item=prior.name if prior else None
        target.custom_qty_before_variation=0
        target.custom_transferred_qty=0
    # Clear any selected_children flag from a previous mapper request; the engine
    # must map every remaining row, not a UI selection.
    selected=frappe.flags.get('selected_children')
    frappe.flags.selected_children=None
    try:
        bo=get_mapped_doc('Vendor Contract',vc.name,{
            'Vendor Contract':{'doctype':'Blanket Order','validation':{'docstatus':['=',1]},
                'field_no_map':['naming_series','amended_from'],
                'field_map':{'vendor':'supplier','contract_start_date':'from_date','contract_end_date':'to_date',
                    'service_type':BO_SERVICE_TYPE_FIELD,'total_operational_hours':BO_HOURS_FIELD}},
            'Vendor Contract Items Table':{'doctype':'Blanket Order Item',
                'field_map':{'item':'item_code','item_tax_template':'custom_item_tax_template','reg_no':BO_ITEM_REG_NO_FIELD},
                'condition':lambda row:bool(row.item) and flt(row.custom_outstanding_qty)>EPS,
                'postprocess':child}},postprocess=header,ignore_permissions=True)
    finally:
        frappe.flags.selected_children=selected
    bo.flags.contract_variation_generated=True
    bo.insert(ignore_permissions=True)
    bo.flags.ignore_permissions=True
    bo.submit()
    return bo.name


def apply_contract_variation(doc,method=None):
    if not cint(doc.get('custom_is_contract_variation')):
        return
    require_enabled()
    if doc.docstatus!=1 or doc.workflow_state!='Second Approved' or doc.status!='Stopped':
        frappe.throw(_('Approved Variation MR is not correctly isolated from normal purchasing demand.'))
    lock_chain(doc.custom_original_material_request)
    if frappe.db.get_value('Material Request',doc.name,'custom_variation_applied'):
        return
    ctx,ordered,by_bo=validate_contract_variation(doc)
    if doc.custom_variation_type==TYPES[0]:
        vc,bo=apply_date_variation(doc,ctx)
    else:
        close_previous_blanket_order(ctx,by_bo)
        new=create_variation_vendor_contract(doc,ctx,ordered)
        vc=new.name
        bo=create_variation_blanket_order(doc,ctx,new)
        frappe.db.set_value('Vendor Contract',ctx.active,dict(custom_contract_status='Superseded',custom_superseded_by=vc))
        if ctx.bo:
            frappe.db.set_value('Blanket Order',ctx.bo,'custom_superseded_by',bo)
        frappe.get_doc('Vendor Contract',ctx.active).add_comment('Info',f'Superseded by {vc} through {doc.name}.')
    doc.db_set(dict(custom_variation_applied=1,custom_resulting_vendor_contract=vc,custom_resulting_blanket_order=bo))
    doc.add_comment('Info',f'Variation applied: Vendor Contract {vc}; Blanket Order {bo or "not required"}.')
    frappe.msgprint(_('Contract Variation applied.'),alert=True,indicator='green')


def validate_variation_cancellation(doc,method=None):
    if doc.get('custom_is_contract_variation') and doc.get('custom_variation_applied'):
        frappe.throw(_('Applied variations require a new reversing variation.'))
    if not doc.get('custom_is_contract_variation'):
        lock_chain(doc.name)
        if managed(doc.name,True):
            frappe.throw(_('Original Material Request is part of a contract variation chain.'))


def protect_submitted_variation(doc,method=None):
    if doc.get('custom_is_contract_variation'):
        frappe.throw(_('An applied Variation MR cannot be edited. Create another variation.'))


def validate_contract_variation_allowed(doc, method=None):
    if not doc.custom_is_contract_variation:
        return

    contract_fields = (
        "custom_original_vendor_contract",
        "custom_previous_vendor_contract",
    )

    checked_contracts = set()

    for fieldname in contract_fields:
        contract = doc.get(fieldname)

        if not contract or contract in checked_contracts:
            continue

        checked_contracts.add(contract)

        variation_allowed = frappe.db.get_value(
            "Vendor Contract",
            contract,
            "custom_variation_allowed"
        )

        if not variation_allowed:
            frappe.throw(
                _(
                    "Variations are not permitted against "
                    "Vendor Contract {0}."
                ).format(contract)
            )

    if not checked_contracts:
        frappe.throw(
            _("Vendor Contract is mandatory for a contract variation.")
        )


def set_variation_mr_type(doc, method=None):
    if cint(doc.get("custom_is_contract_variation")):
        doc.custom_mr_type = "Variation"