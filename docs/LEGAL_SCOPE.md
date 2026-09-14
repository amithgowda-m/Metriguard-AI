# Legal scope and limitations

## What this system is

An **automated screening aid** for enforcement officers working under the Legal
Metrology Act, 2009 and the Legal Metrology (Packaged Commodities) Rules, 2011.

## What it is not

It is **not** a legal determination engine. No output constitutes a finding of
non-compliance in law. Every output is indicative and subject to the judgement of an
authorised officer.

## Sources

Rules were transcribed from the Legal Metrology (Packaged Commodities) Rules, 2011 —
G.S.R. 202(E) dated 07.03.2011, as amended up to G.S.R. (E) dated 31.10.2021 —
together with the Legal Metrology (Packaged Commodities) Amendment Rules, 2022 for
the unit sale price provision.

A text extract of the source used is retained at
`legal/LMPC_Rules_2011_source_text.txt` so any rule in the system can be traced back
to the words it came from.

**No legal requirement in this system was invented.** Every rule carries
`legal_reference`, `source` and `version`.

## What is automated, and how reliably

| Requirement | Automated? | Reliability |
| --- | --- | --- |
| Presence of manufacturer/packer/importer | Yes | High for printed labels |
| Country of origin (imports) | Yes | High |
| Generic/common name | Yes | Moderate — depends on explicit labelling |
| Net quantity presence and units | Yes | High |
| Month/year of manufacture | Yes | High, with format validation |
| Best before (perishables) | Yes | High; expired dates escalated |
| MRP presence | Yes | High |
| MRP "inclusive of all taxes" wording | Yes | High |
| MRP in Indian currency | Partial | Absent symbol → review, not failure |
| Single unambiguous MRP | Partial | Always routed to review |
| Consumer care details | Yes | High — requires both phone and email |
| Unit sale price | Yes | Moderate |
| **Character height (Rule 7)** | **No** | **Requires physical calibration; otherwise field verification** |
| **Width ratio (Rule 7(3))** | **Partial** | Estimated from OCR boxes; sensitive to letter spacing |
| **Legibility (Rule 9(1)(a))** | **Partial** | Machine indicator only, not a statutory measurement |
| **Colour contrast (Rule 9(1)(b))** | **Partial** | Photographic contrast ≠ printed contrast; always review |
| Language (Rule 9(4)) | Partial | Latin and Devanagari only |
| **PDP placement (Rule 8(1))** | **Partial** | Inferred from user-assigned image category |
| E-commerce declarations (Rule 6(10)) | Yes | Depends on screenshot completeness |
| Price above MRP (Rule 18(1)) | Yes | High when both sources are supplied |

## Requirements deliberately not automated

Several provisions are physical or contextual and cannot be honestly determined from
a photograph:

- Actual printed character height in millimetres
- Whether a panel is truly the *principal* display panel
- Printed ink contrast under normal viewing conditions
- The prescribed clear space around the quantity declaration
- Whether a declaration is blown, formed or moulded (which changes the Rule 7
  threshold and exempts the contrast requirement)
- Commodity-specific quantity requirements in the Schedules

For each of these the system reports what it can measure, states plainly what it
cannot, and returns `REQUIRES FIELD VERIFICATION`.

## Exemptions not modelled

The proviso to Rule 6(1) exempts certain packages (for example bidis and incense
sticks) from the manufacture-date declaration; food articles are governed by the
Food Safety and Standards Act, 2006 for several declarations; cosmetics by the Drugs
and Cosmetics Rules, 1945. These cross-references are noted in the rule text shown to
the inspector but are **not** automatically applied. An officer must consider them.

## Use of findings

Findings should be treated as **leads for inspection**, not as evidence of an
offence. Before any action:

1. Verify the finding against the physical package
2. Measure physical dimensions with a calibrated instrument
3. Consider applicable exemptions and other governing law
4. Record the officer's own determination

The system is built to support exactly this: every finding carries its evidence, its
confidence and its recommended action, and the inspector's decision is what is
recorded and reported.

## Precedence

**The Legal Metrology Act, 2009 and the Rules made under it, as published in the
Gazette of India, prevail over anything in this software in case of any discrepancy.**
