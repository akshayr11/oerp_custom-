import frappe


def check_installation():
    from oerp_custom.oerp_custom.custom_dt.contract_variation_fields import CUSTOM_FIELDS
    from . import contract_variation as cv
    errors=[]
    warnings=[]
    def missing_fields(dt, names):
        if not frappe.db.exists('DocType',dt):
            errors.append(f'Missing DocType: {dt}')
            return
        meta=frappe.get_meta(dt)
        for name in names:
            if not meta.has_field(name):
                errors.append(f'Missing field: {dt}.{name}')
    for dt,fields in CUSTOM_FIELDS.items():
        missing_fields(dt,[f['fieldname'] for f in fields])
    required={
        'Material Request':['custom_by_material_','custom_by_service_','custom_by_hiring_','custom_by_assets_','custom_service_type','workflow_state'],
        'Vendor Contract':['material_request','company','vendor','contract_no','contract_start_date','contract_end_date','service_type','vendor_contract_items_table','contract_value'],
        'Vendor Contract Items Table':['item','qty','rate','currency','uom','item_tax_template','reg_no'],
        'Blanket Order':['custom_vendor_contract','custom_contract_service_type','custom_total_operational_hours'],
        'Blanket Order Item':['custom_item_tax_template','custom_ordered_value','custom_reg_no'],
        'Purchase Order Item':['custom_vendor_contract','blanket_order','material_request','material_request_item','net_amount','stock_qty'],
    }
    for dt,names in required.items(): missing_fields(dt,names)
    if frappe.db.exists('DocType','Vendor Contract'):
        df=frappe.get_meta('Vendor Contract').get_field('contract_no')
        if df and df.unique: errors.append('Vendor Contract.contract_no must not be globally unique; revisions reuse it.')
    wf=frappe.db.get_value('Workflow',{'document_type':'Material Request','is_active':1},'name')
    if not wf:
        errors.append('Active Material Request workflow not found.')
    else:
        workflow=frappe.get_doc('Workflow',wf)
        if workflow.workflow_state_field!='workflow_state' or not any(s.state=='Second Approved' and str(s.doc_status)=='1' for s in workflow.states):
            errors.append('Expected workflow_state and Second Approved (docstatus 1).')
    def paths(x): return [x] if isinstance(x,str) else list(x or [])
    events=frappe.get_hooks('doc_events') or {}
    checks=[('Material Request','before_submit','oerp_custom.doctype_functions.contract_variation.before_submit_variation'),
        ('Material Request','on_submit','oerp_custom.doctype_functions.contract_variation.apply_contract_variation'),
        ('Vendor Contract','on_submit','oerp_custom.doctype_functions.contract_variation_integration.create_blanket_order_on_submit'),
        ('Purchase Order','validate','oerp_custom.doctype_functions.contract_variation_integration.validate_contract_scope'),
        ('Purchase Order','before_submit','oerp_custom.doctype_functions.contract_variation_integration.po_guard'),
        ('Blanket Order','validate','oerp_custom.doctype_functions.contract_variation_integration.guard_blanket_order')]
    for dt,event,fn in checks:
        actual=paths(events.get(dt,{}).get(event))
        if actual.count(fn)!=1: errors.append(f'Expected one hook {dt}.{event}: {fn}; found {actual.count(fn)}.')
    for dt,event,fn in [('Vendor Contract','on_submit','oerp_custom.overrides.vendor_contract.create_blanket_order_on_submit'),('Purchase Order','validate','oerp_custom.overrides.purchase_order.validate_contract_scope')]:
        if fn in paths(events.get(dt,{}).get(event)): errors.append(f'Duplicate original hook is still registered: {fn}')
    rpc=frappe.get_hooks('override_whitelisted_methods') or {}
    key='erpnext.controllers.accounts_controller.update_child_qty_rate'
    expected='oerp_custom.doctype_functions.contract_variation_integration.update_child_qty_rate'
    if not paths(rpc.get(key)) or paths(rpc.get(key))[-1]!=expected:
        errors.append(f'Effective Update Items override is not the variation guard: {key}')
    if 'oerp_custom.doctype_functions.contract_variation_integration.PurchaseOrderVariationMixin' not in paths((frappe.get_hooks('extend_doctype_class') or {}).get('Purchase Order')):
        errors.append('PO variation tax mixin is not registered.')
    # This file existed in the supplied archive, but its hook was not registered.
    if 'oerp_custom.overrides.purchase_receipt_contract.set_vendor_contract_from_po' not in paths(events.get('Purchase Receipt',{}).get('validate')):
        warnings.append('Existing PR contract-header helper is not registered in validate. Not changed by this package.')
    if 'oerp_custom.overrides.purchase_order.PurchaseOrderBlanketOrderMixin' not in paths((frappe.get_hooks('extend_doctype_class') or {}).get('Purchase Order')):
        warnings.append('Existing normal-PO tax mixin not registered; package applies its tax helper only for varied contracts.')
    warnings.append('Check Purchase User/Manager and requester permissions, actual workflow transitions, ERPNext stock-planning and PO concurrency on a test site.')
    result={'ready_for_test':not errors,'variations_enabled':cv.enabled(),'errors':errors,'warnings':warnings}
    print(frappe.as_json(result,indent=2))
    return result
