# Country: India

## Run settings

```json
{
  "country": "india",
  "sources": ["naukri", "linkedin", "indeed", "foundit-in", "instahyre"],
  "weekday_window_days": 1,
  "monday_window_days": 3,
  "monday_extra": "company_career_pages",
  "location_keywords": ["India", "Bengaluru", "Bangalore", "Chennai", "Hyderabad", "Pune", "Mumbai", "Gurgaon", "Gurugram", "Noida", "Delhi", "Kolkata", "Ahmedabad", "Kochi"]
}
```

Planned cost at default caps ≈ $0.21 per run.

## Company watchlist (career pages, checked on `company_watchlist_day` — free)

**Edit this list to your own targets:**

- Sarvam AI · Krutrim · Fractal Analytics · Juspay · Postman · Freshworks

## Work authorisation

- No work permit needed for Indian citizens. Route score is normally 5.
- Gate G7 does not apply, except posts limited to a specific state domicile or to government categories the candidate doesn't meet.

## Notice period (India-specific check)

- Many posts ask for "immediate joiners" or "≤ 30 days notice".
- Compare with `config/profile.yml → candidate.notice_period_days`.
- If the post asks for less: do NOT drop — add flag `🚩 Notice: wants ≤ N days` and lower Route score by 1.

## Salary format

- Quoted as **annual CTC in Lakhs per annum (LPA)**. Show: `₹ 12–18 LPA`.
- Monthly figures → × 12 ÷ 1,00,000 to get LPA.
- "Not disclosed" is very common — write "Not stated".

## Apply routes

| Source | How to apply |
|--------|--------------|
| Naukri | Naukri apply (needs a Naukri profile) or company link |
| LinkedIn | Easy Apply or company site |
| Indeed | Indeed apply or company site |
| Foundit | Foundit apply or the off-site link |
| Instahyre | Instahyre "Interested" (needs a profile) |

## Local red flags

- Any fee: "registration fee", "training fee", "security deposit" → Suspicious.
- "Work from home data entry, earn ₹50k/week" style posts → Suspicious.
- Consultant posts with no company named → mark "Agency", Legitimacy −1.
