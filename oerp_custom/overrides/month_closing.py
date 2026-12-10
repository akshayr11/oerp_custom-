"""Month Closing: a plain (non-submittable) record, enabled/disabled exactly like Accounting
Period. Once it's enabled, the document types checked "Closed" in its table (every type is
listed, pre-checked, as soon as the record is created) dated in that month cannot be submitted
or cancelled, except by the Exempted Role.

Period Closing Voucher: Closing Type "Yearly" takes the whole Fiscal Year (From / To read-only)
and the Closing Account Head defaults to the company's Retained Earnings account.
"""

import calendar

import frappe
from frappe import _
from frappe.utils import formatdate, getdate

MONTHS = list(calendar.month_name)[1:]
CACHE_KEY = "oerp_custom:month_closing_doctypes"
DATE_FIELDS = ("posting_date", "transaction_date")

# Default/allowed Closed Documents list for Month Closing (confirmed with the user; not the
# generic core period_closing_doctypes hook list).
CLOSABLE_DOCTYPES = [
	"Purchase Receipt",
	"Landed Cost Voucher",
	"Stock Entry",
	"Purchase Invoice",
	"Delivery Note",
	"Sales Invoice",
	"Journal Entry",
	"Payment Entry",
	"Payroll Entry",
	"Stock Reconciliation",
	"Payment Reconciliation",
	"Bank Clearance",
	"Asset",
]


@frappe.whitelist()
def document_type_query(doctype, txt, searchfield, start, page_len, filters):
	return [[d] for d in CLOSABLE_DOCTYPES if txt.lower() in d.lower()]


def get_month_dates(month, year):
	if month not in MONTHS or not year:
		frappe.throw(_("Select the Month and Year"))
	m = MONTHS.index(month) + 1
	year = int(year)
	return getdate(f"{year}-{m:02d}-01"), getdate(f"{year}-{m:02d}-{calendar.monthrange(year, m)[1]}")


# ---------------------------------------------------------------- blocking

def get_closed_doctypes():
	"""Document types closed in any enabled Month Closing (cached; cleared on save / delete)."""

	def generator():
		mc = frappe.qb.DocType("Month Closing")
		mcd = frappe.qb.DocType("Month Closing Document")
		rows = (
			frappe.qb.from_(mc)
			.join(mcd)
			.on(mcd.parent == mc.name)
			.select(mcd.document_type)
			.where((mc.disabled == 0) & (mcd.closed == 1))
			.distinct()
		).run(as_dict=True)
		return [r.document_type for r in rows]

	return frappe.cache.get_value(CACHE_KEY, generator)


def clear_cache():
	frappe.cache.delete_value(CACHE_KEY)
	# a lookup before the commit (or a rollback) could have cached the old list
	frappe.db.after_commit.add(lambda: frappe.cache.delete_value(CACHE_KEY))
	frappe.db.after_rollback.add(lambda: frappe.cache.delete_value(CACHE_KEY))


def check_month_closing(doc, method=None):
	"""doc_events "*" before_submit / before_cancel."""
	if doc.doctype not in (get_closed_doctypes() or []):
		return

	posting_date = next((doc.get(f) for f in DATE_FIELDS if doc.get(f)), None)
	if not posting_date:
		return

	mc = frappe.qb.DocType("Month Closing")
	mcd = frappe.qb.DocType("Month Closing Document")
	query = (
		frappe.qb.from_(mc)
		.join(mcd)
		.on(mcd.parent == mc.name)
		.select(mc.name, mc.month, mc.year, mc.exempted_role)
		.where(
			(mc.disabled == 0)
			& (mcd.closed == 1)
			& (mcd.document_type == doc.doctype)
			& (mc.from_date <= getdate(posting_date))
			& (mc.to_date >= getdate(posting_date))
		)
	)
	if doc.get("company"):
		query = query.where(mc.company == doc.company)

	roles = frappe.get_roles()
	for closing in query.run(as_dict=True):
		if closing.exempted_role and closing.exempted_role in roles:
			continue
		action = _("cancelled") if method == "before_cancel" else _("submitted")
		frappe.throw(
			_("{0} is closed for {1} {2} ({3}). {4} dated {5} cannot be {6}.").format(
				_(doc.doctype),
				_(closing.month),
				closing.year,
				frappe.get_desk_link("Month Closing", closing.name),
				_(doc.doctype),
				formatdate(posting_date),
				action,
			),
			title=_("Month Closed"),
		)


# ------------------------------------------------- Period Closing Voucher

def get_retained_earnings_account(company):
	if not company:
		return None
	account = frappe.get_cached_value("Company", company, "retained_earnings_account")
	if account:
		return account
	accounts = frappe.get_all(
		"Account",
		filters={
			"company": company,
			"is_group": 0,
			"disabled": 0,
			"root_type": ("in", ["Equity", "Liability"]),
			"account_name": ("like", "%retained earning%"),
		},
		pluck="name",
		limit=2,
	)
	return accounts[0] if len(accounts) == 1 else None


@frappe.whitelist()
def get_closing_defaults(company, fiscal_year=None):
	frappe.has_permission("Period Closing Voucher", "read", throw=True)
	out = {"closing_account_head": get_retained_earnings_account(company)}
	if fiscal_year:
		out["period_start_date"], out["period_end_date"] = frappe.db.get_value(
			"Fiscal Year", fiscal_year, ["year_start_date", "year_end_date"]
		)
	return out


def set_period_closing_defaults(doc, method=None):
	"""Period Closing Voucher before_validate."""
	if not doc.closing_account_head:
		doc.closing_account_head = get_retained_earnings_account(doc.company)

	if (doc.get("closing_type") or "Yearly") == "Yearly" and doc.fiscal_year:
		doc.period_start_date, doc.period_end_date = frappe.db.get_value(
			"Fiscal Year", doc.fiscal_year, ["year_start_date", "year_end_date"]
		)


def make_fields():
	"""bench execute oerp_custom.overrides.month_closing.make_fields"""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	company_meta = frappe.get_meta("Company")
	company_after = next(
		f
		for f in ("role_allowed_for_frozen_entries", "accounts_frozen_till_date", "round_off_account")
		if company_meta.has_field(f)
	)
	create_custom_fields(
		{
			"Period Closing Voucher": [
				{
					"fieldname": "closing_type",
					"fieldtype": "Select",
					"label": "Closing Type",
					"options": "Yearly\nCustom Period",
					"default": "Yearly",
					"reqd": 1,
					"insert_after": "company",
					"description": "Yearly: the whole Fiscal Year is closed",
				}
			],
			"Company": [
				{
					"fieldname": "retained_earnings_account",
					"fieldtype": "Link",
					"label": "Retained Earnings Account",
					"options": "Account",
					"insert_after": company_after,
					"description": "Default Closing Account Head of the Period Closing Voucher",
				}
			],
		},
		update=True,
	)
	for field in ("period_start_date", "period_end_date"):
		make_property_setter(
			"Period Closing Voucher",
			field,
			"read_only_depends_on",
			"eval:doc.closing_type=='Yearly'",
			"Data",
			validate_fields_for_doctype=False,
		)
	frappe.db.sql(
		"update `tabPeriod Closing Voucher` set closing_type='Custom Period' where ifnull(closing_type, '')=''"
	)
	frappe.db.commit()
	print("Closing Type on Period Closing Voucher, Retained Earnings Account on Company: done")
	for company in frappe.get_all("Company", pluck="name"):
		print(f"{company}: Retained Earnings account -> {get_retained_earnings_account(company) or 'NOT FOUND, set it on the Company'}")
