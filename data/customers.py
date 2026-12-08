"""Demo customer fixtures for VyapaarMate.

These are HAND-WRITTEN DEMO RECORDS, not real customers. The UI labels them as
demo data and the seed step inserts them into the demo business only.
Amounts are integer paise.
"""

DEMO_CUSTOMERS = [
    {
        "key": "C001",
        "name": "Ravi Stores (demo)",
        "language": "ta-en",
        "credit_limit_paise": 500_000,   # ₹5,000
        "unpaid_paise": 0,
        "prices_paise": {},              # no special pricing
    },
    {
        "key": "C002",
        "name": "Kumar Provision (demo)",
        "language": "ta",
        "credit_limit_paise": 300_000,   # ₹3,000
        "unpaid_paise": 280_000,         # ₹2,800 already outstanding
        "prices_paise": {"P002": 52_000},  # ₹520 instead of ₹550
    },
    {
        "key": "C003",
        "name": "Anand General Store (demo)",
        "language": "en",
        "credit_limit_paise": 0,          # cash only
        "unpaid_paise": 0,
        "prices_paise": {},
    },
]
