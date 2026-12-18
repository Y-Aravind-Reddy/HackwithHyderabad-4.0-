"""CRM account profiles. These are the static account record; history lives in Hindsight."""

from __future__ import annotations

from dataclasses import dataclass, field


class UnknownAccountError(KeyError):
    pass


@dataclass(frozen=True)
class AccountProfile:
    id: str
    name: str
    industry: str
    stage: str
    deal_value_usd: int
    term: str
    rep: str
    close_date: str
    competitor: str
    stakeholders: list[str] = field(default_factory=list)


ACCOUNTS: list[AccountProfile] = [
    AccountProfile(
        id="northwind-freight",
        name="Northwind Freight Co.",
        industry="Regional trucking and logistics, 1,800 employees, 14 terminals",
        stage="Negotiation",
        deal_value_usd=420_000,
        term="3-year platform subscription",
        rep="Alex Morgan",
        close_date="2027-01-29",
        competitor="RouteGrid",
        stakeholders=[
            "Dana Whitfield, VP Operations (champion)",
            "Marcus Lee, CFO (economic buyer)",
            "Priya Raman, Director of IT Security",
        ],
    ),
    AccountProfile(
        id="helix-diagnostics",
        name="Helix Diagnostics",
        industry="Diagnostic lab network, 9 sites across the EU and US",
        stage="Legal review",
        deal_value_usd=185_000,
        term="2-year subscription",
        rep="Alex Morgan",
        close_date="2027-02-12",
        competitor="Clarion Analytics",
        stakeholders=[
            "Dr. Ananya Rao, Chief Medical Informatics Officer (sponsor)",
            "Tomas Brandt, Head of Procurement",
            "Ilse Vermeer, General Counsel (EU)",
        ],
    ),
    AccountProfile(
        id="brightline-outdoor",
        name="Brightline Outdoor Retail",
        industry="Specialty outdoor retail, 62 stores plus e-commerce",
        stage="Expansion proposal",
        deal_value_usd=96_000,
        term="1-year renewal plus 40 added stores",
        rep="Jordan Ellis",
        close_date="2027-01-15",
        competitor="Not yet named",
        stakeholders=[
            "Elena Ortiz, COO (sponsor)",
            "Sam Whitaker, Head of Store Systems",
        ],
    ),
]

_BY_ID = {account.id: account for account in ACCOUNTS}


def get_account(account_id: str) -> AccountProfile:
    try:
        return _BY_ID[account_id]
    except KeyError as exc:
        raise UnknownAccountError(account_id) from exc
