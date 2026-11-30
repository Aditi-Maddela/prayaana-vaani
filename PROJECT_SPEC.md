# Prayaana Vaani · Project Specification

Voice-first ticketing prototype for TGSRTC bus conductors.
Scaler × Wispr Flow hackathon — **"India Runs on Voice"**.

> **How to read the numbers in this document**
> - **[Reported]** — published by TGSRTC, the Telangana government or news media (sources at the end).
> - **[Estimate]** — our team's estimate or arithmetic; not independently verified.
> - **[Target]** — a goal for a pilot. **Not yet measured**; the prototype has not been tested
>   with conductors on real buses.
>
> Prayaana Vaani is **not** connected to any TGSRTC system.

---

## 1. Problem

A TGSRTC conductor issues every ticket on a handheld keypad machine (ETIM) while standing in a
crowded, noisy, moving bus, often holding cash and checking passes at the same time. For each
passenger group they scroll menus to pick the ticket type, count and destination stage.

Since December 2023, the **Mahalakshmi** scheme lets women, girls and transgender persons of
Telangana travel free on Palle Velugu, Express, City Ordinary and Metro Express buses — but each
of them still receives a **₹0 "zero ticket"**, which the state uses to reimburse TGSRTC. Free
travel did not remove ticketing work; it multiplied it.

## 2. Scale and frequency

| Fact | Value | Label |
|---|---|---|
| Daily passengers | **55–62 lakh** (Transport Minister: ~60 lakh in Mar 2026; 62.34 lakh in budget remarks) | [Reported] |
| Fleet | **9,000+ buses** (9,375 on TGSRTC's site as of 31-01-2026; 10,081 in budget remarks) | [Reported] |
| Women travelling free daily | **~30–35 lakh** (TGSRTC MD: average 35 lakh women daily) | [Reported] |
| Zero tickets issued so far | **290+ crore** (March 2026) | [Reported] |
| State reimbursement for zero tickets | ~₹359 crore per month (₹4,305 crore allocated for 2025–26) | [Reported] |
| Tickets per conductor shift | **800–1,500+** on busy routes, **2,000+** in festival rushes | [Estimate] — not verified |
| Fleet-wide average per shift | ~300–350 (≈60 lakh passengers ÷ ~9,400 buses ÷ 2 shifts) | [Estimate] — arithmetic |

Every ticket — paid or ₹0 — is a manual interaction, repeated hundreds of times per shift.

**Replicable:** similar free-travel schemes run in **Andhra Pradesh (Stree Shakti, since
15 Aug 2025)** and **Karnataka (Shakti, since June 2023)** [Reported], with the same
"zero ticket for every woman" workload.

## 2b. Evidence that conductors face this today

| Evidence | Source | Label |
|---|---|---|
| Bus occupancy rose from 67% to 89% after Mahalakshmi; the crush makes it hard for conductors to hand out tickets, while they also give change and check Aadhaar or passes | Siasat, *In Hyderabad, TGSRTC buses are strained and women pay the price* | [Reported] |
| Buses built for 49–54 passengers carry around 80; conductors must verify IDs and issue zero tickets | TGNNS, *Mahalakshmi Free Bus Scheme: Celebrating 200 Crore Rides* (2025) | [Reported] |
| 1,417 special buses run for the Dasara rush | Telangana Today, *TGSRTC runs 1,417 special buses to manage Dasara travel rush* | [Reported] |
| "Mahalakshmi scheme enhances work burden on TGSRTC employees" | Telangana Today (headline) | [Reported] |
| Zero tickets issued wrongly (e.g. a Mahalakshmi ticket to a male passenger) | Telangana Today; Munsif Daily | [Reported] |
| In a rush, a zero ticket is sometimes issued to the **next stage** instead of the passenger's real stop, so ₹5–₹10 more is reimbursed for that trip | First-hand field observation by the builder; **not yet found in published reports** | [Estimate] |

**Illustrative cost of the "next stage" problem:** if 1% of ~35 lakh daily zero tickets were ₹5 too
high, that is 35,000 × ₹5 = **₹1.75 lakh a day ≈ ₹6.4 crore a year** [Estimate]. Prayaana Vaani issues
the exact stop the conductor speaks, matched against the route.

## 3. Cost of the problem (expected effects — not measured)

- **Revenue leakage:** on short, crowded hops a conductor who cannot keep up with menu scrolling
  may miss collecting paid fares before passengers get off.
- **Lost reimbursement accounting:** a Mahalakshmi passenger who is not issued a ₹0 ticket during
  a rush is not counted, so the trip is not reimbursed to TGSRTC.
- **Longer dwell time:** slow ticketing at busy stops keeps buses standing longer, burning fuel
  and delaying the trip.

These are reasoned effects of slow ticketing, **not measured losses**; measuring them needs
TGSRTC operational data.

## 4. Why existing solutions fall short

| Approach | Gap |
|---|---|
| **Legacy keypad ETIMs** | Slow, two-handed menu scrolling; hard in a moving, noisy bus. |
| **Passenger mobile / QR ticketing apps** | Leave out elderly, rural and non-smartphone riders — and Mahalakshmi riders still need a conductor-issued zero ticket. |
| **Standard NCMC tap cards** | Speed up payment, but the conductor still selects the destination stage by hand. |

**How Prayaana Vaani addresses these (in the prototype):**
- One spoken sentence carries type, count and stop, in Telugu, Hindi, English or a mix.
- **Card tap + speak the stop** (simulated card in the prototype).
- A **UPI QR built from the server-calculated total** appears automatically for paid tickets;
  ₹0 tickets show **₹0 FREE PASS**.
- The conductor always confirms the receipt before a ticket is issued.

## 5. Success metrics (targets for a pilot)

| Metric | Target | How it would be measured |
|---|---|---|
| Ticket issuance time | **>30% faster** — from ~12–15 s on a keypad [Estimate] to ~3–4 s by voice [Estimate] | Time from first touch to confirmed ticket, voice vs keypad, same routes |
| First-try voice confirmation | **≥90%** of voice orders confirmed without re-speaking, across Telugu, Hindi, English and Tenglish | Share of tickets confirmed on the first recognised sentence |
| Conductor voice adoption | **≥70%** of tickets issued by voice rather than keypad | Already tracked: "By voice" share in Today's Shift (`by_method` in `/api/summary`) |

All three are **[Target]** values. None has been measured with real conductors yet.

## 6. Prototype scope

- Voice parsing (te-IN / hi-IN / en-IN, mixed scripts), stop matching per route, follow-up
  questions, corrections.
- Passenger types: Full, Half (child), Mahalakshmi, Senior, Student — with fare and eligibility
  rules taken only from identifiable sources; anything unverified is blocked, not guessed.
- Server-side fares, idempotent ticket saving, payment states (cash / manually verified UPI).
- Manual keypad and typed input as fallbacks; a simulated smart-card tap.
- Out of scope: real ETIM hardware, printers, TGSRTC servers, NCMC card readers, payment-gateway
  confirmation. See README → Limitations.

## 7. Sources

- TGSRTC — About the Corporation (fleet as on 31-01-2026): https://tgsrtc.telangana.gov.in/about-the-corporation
- Transport Minister's budget remarks (fleet, 62.34 lakh daily passengers): https://hyderabadnewshunt.com/ponnam-prabhakar-rtc-budget-assembly-telangana/
- Telangana Today, RTC strike report (54–60 lakh daily, ~9,000 buses): https://telanganatoday.com/rtc-strike-disrupts-transport-across-telangana-losses-mount
- The Week / PTI, 290 crore zero tickets, 35 lakh women daily (Mar 2026): https://www.theweek.in/wire-updates/national/2026/03/29/mahalakshmi-scheme-zero-tickets-cross-290-cr-women-passengers-save-rs-10-000-cr-on-travel-exp.html
- Telangana Today, TSRTC issues zero tickets to women: https://telanganatoday.com/tsrtc-issues-zero-tickets-to-women-passengers
- Deccan Herald, Andhra Pradesh launches Stree Shakti: https://www.deccanherald.com/india/andhra-pradesh/tdp-led-andhra-govt-launches-stree-shakti-free-bus-travel-scheme-for-women-on-independence-day-3683012
- Vikaspedia, free bus travel for women (Karnataka Shakti): https://en.vikaspedia.in/viewcontent/women/women-empowerment/free-bus-travel-for-women
- Siasat, TGSRTC buses are strained: https://www.siasat.com/in-hyderabad-tgsrtc-buses-are-strained-and-women-pay-the-price-3544788/
- Telangana Today, work burden on TGSRTC employees: https://telanganatoday.com/mahalakshmi-scheme-enhances-work-burden-on-tgsrtc-employees
- Telangana Today, 1,417 special buses for Dasara: https://telanganatoday.com/tgsrtc-runs-1417-special-buses-to-manage-dasara-travel-rush
- TGNNS, 200 crore rides and overcrowding: https://www.tgnns.com/telangana/mahalakshmi-free-bus-scheme-celebrating-200-crore-rides-for-women-in-telangana/2025/07/22/
- Telangana Today, Mahalakshmi ticket to male passenger: https://telanganatoday.com/rtc-bus-conductor-issues-mahalakshmi-ticket-to-male-passenger-in-hyderabad
- Munsif Daily, Mahalakshmi ticket issued to a man: https://munsifdaily.com/hyderabad-rtc-scandal-conductor-issues/
- The South First, what drivers and conductors face: https://thesouthfirst.com/telangana/challenges-drivers-conductors-telanganas-mahalakshmi-scheme/
