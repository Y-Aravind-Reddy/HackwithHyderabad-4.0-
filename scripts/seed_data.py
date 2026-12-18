"""Synthetic but realistic call history for three fictional enterprise accounts.

Each entry is a CRM-style call note. Scripts load them into Hindsight with their real dates,
so the agent has a deal history to draw on before the first demo question is asked.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeedNote:
    account_id: str
    date: str  # YYYY-MM-DD
    topic: str
    text: str


SEED_NOTES: list[SeedNote] = [
    # ---------- Northwind Freight Co. : 3-year platform, $420k, in negotiation ----------
    SeedNote("northwind-freight", "2026-02-10", "stakeholder",
             "Discovery call with Dana Whitfield (VP Operations, champion). Detention fees from late dispatch "
             "run about $38k a month. She wants real-time ETA visibility across 14 terminals. Current stack is "
             "spreadsheets plus a legacy TMS. She offered to bring IT Security in early."),
    SeedNote("northwind-freight", "2026-03-03", "security",
             "Priya Raman (Director of IT Security) sent a security questionnaire. Requires a SOC 2 Type II report, "
             "a data processing addendum, and US-only hosting for shipper PII. Action: send SOC 2 report under NDA."),
    SeedNote("northwind-freight", "2026-03-24", "stakeholder",
             "Platform demo went well for the dispatch team. Marcus Lee (CFO) joined late and asked for a 3-year "
             "total cost of ownership comparison against building in-house."),
    SeedNote("northwind-freight", "2026-04-14", "objection",
             "Marcus objected to per-seat pricing. 310 dispatcher seats come to $560k a year at list. Rep floated a "
             "site-based licence. Marcus wants a firm number before the Q2 budget lock."),
    SeedNote("northwind-freight", "2026-05-06", "competitor",
             "RouteGrid is in the running. Their rep quoted $360k a year with an 18% first-year discount and a free "
             "integration sprint. Dana said RouteGrid's dashboard looks dated but the price is hard to ignore."),
    SeedNote("northwind-freight", "2026-05-27", "pricing",
             "Proposed $412k a year with a 12% multi-year ramp. Marcus wants payment moved to annual in advance. "
             "Rep's discount approval limit is 15%; anything beyond that needs VP Sales sign-off."),
    SeedNote("northwind-freight", "2026-06-18", "next_step",
             "Sent the ROI model: projected $1.1M reduction in detention and overtime over 3 years, based on Dana's "
             "April figures. Marcus said finance would review. No reply since. Next step: follow up on the ROI "
             "review and propose quarterly billing in advance."),

    # ---------- Helix Diagnostics : 2-year subscription, $185k, in legal review ----------
    SeedNote("helix-diagnostics", "2026-02-18", "stakeholder",
             "Discovery with Dr. Ananya Rao (CMIO, sponsor). She wants one analytics layer across nine labs. Pain: "
             "duplicate test-ordering records. FY27 budget is approved. Procurement (Tomas Brandt) joined from day one."),
    SeedNote("helix-diagnostics", "2026-03-12", "security",
             "Ilse Vermeer (General Counsel, EU) blocked progress: EU lab data must stay in the EU region. Our default "
             "US hosting does not meet that. Need EU-region deployment confirmed in writing before legal review."),
    SeedNote("helix-diagnostics", "2026-04-08", "competitor",
             "Clarion Analytics is pitching an on-prem option for the EU labs at $150k a year. Tomas is using it as "
             "leverage. Ananya said on-prem would delay rollout by two quarters."),
    SeedNote("helix-diagnostics", "2026-05-05", "pricing",
             "Quoted $185k a year for 2 years. Tomas asked for 25% off in exchange for a 3-year term. Rep declined the "
             "25%, offered 8% plus EU hosting at no charge. Rep's approval limit is 10%."),
    SeedNote("helix-diagnostics", "2026-06-02", "objection",
             "Ilse's redlines to the data processing addendum: 30-day breach notification (we offer 72 hours), audit "
             "rights, and approval of the sub-processor list. Redlines sent to our legal team."),
    SeedNote("helix-diagnostics", "2026-07-21", "timeline",
             "Our legal agreed to 48-hour breach notice. Audit rights are still open. Ananya wants go-live for the Q1 "
             "cohort, which depends on signing by mid-February."),

    # ---------- Brightline Outdoor Retail : renewal plus 40 stores, $96k ----------
    SeedNote("brightline-outdoor", "2026-03-05", "stakeholder",
             "Elena Ortiz (COO, sponsor) wants to add 40 stores and move e-commerce order sync to the new platform. "
             "The previous vendor's implementation ran 11 weeks late and cost trust with store managers."),
    SeedNote("brightline-outdoor", "2026-04-02", "timeline",
             "Elena needs the 40 new stores live before the January 2027 renewal. Sam Whitaker (Head of Store Systems) "
             "says store systems freeze from Nov 1 to Jan 10 for holiday peak, so all rollout must finish by Oct 31."),
    SeedNote("brightline-outdoor", "2026-05-14", "objection",
             "Sam is worried about training 620 store associates. He asked for on-site training in all 40 stores. We "
             "offered a virtual program. Sam wants a hands-on pilot in 3 stores first."),
    SeedNote("brightline-outdoor", "2026-06-09", "pricing",
             "Proposed $96k for the 1-year renewal plus 40 stores at $1,600 each. Elena asked for 10% off to match the "
             "previous vendor's offer. Rep's maximum without escalation is 8%."),
    SeedNote("brightline-outdoor", "2026-07-08", "timeline",
             "Sam flagged that a pilot starting in September leaves only seven weeks before the freeze. Elena said a "
             "rollout slipping past Oct 31 means keeping the old system for another renewal cycle. Next step: confirm "
             "pilot start date and whether the 40-store rollout can be phased."),
]
