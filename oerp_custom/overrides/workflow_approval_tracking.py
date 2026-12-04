# Workflow Approval Details: who performed each workflow transition, matching
# the field-per-state pattern already used on Material Request
# (custom_drafted_by / custom_sent_for_review_by / custom_reviewed_by /
# custom_first_approved_by / custom_second_approved_by -- built on production,
# never committed). Hiring Receipt and Equipment Timesheet have a simpler
# Draft -> Transport Officer Final Approval -> Approved/Rejected workflow, so
# they get the same mechanism with fewer, differently-named fields.

import frappe

DRAFTED_BY_FIELD = "custom_drafted_by"

# One mapping per doctype: workflow_state reached -> field to stamp with the
# acting user. Checked against doc.workflow_state, which apply_workflow()
# already sets to the target state before save()/submit() runs validate().
STATE_FIELD_MAP = {
	"Hiring Receipt": {
		"Transport Officer Final Approval": "custom_reviewed_by",
		"Approved": "custom_approved_by",
		"Rejected": "custom_rejected_by",
	},
	"Equipment Timesheet": {
		"Transport Officer Final Approval": "custom_reviewed_by",
		"Approved": "custom_approved_by",
		"Rejected": "custom_rejected_by",
	},
}


def set_drafted_by(doc, method=None):
	doc.set(DRAFTED_BY_FIELD, frappe.session.user)


def track_workflow_approver(doc, method=None):
	fieldname = STATE_FIELD_MAP.get(doc.doctype, {}).get(doc.workflow_state)
	# Only the first save that reaches a state stamps it -- a later edit
	# allowed in that same state (e.g. a re-save while still Approved)
	# must not overwrite who actually approved it.
	if fieldname and not doc.get(fieldname):
		doc.set(fieldname, frappe.session.user)
