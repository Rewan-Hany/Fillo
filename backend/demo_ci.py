"""Local classroom demo. No forms submitted, no API calls, no training."""
from app.matching import build_plan

examples = [
    (["Cellular contact", "المدينة"], {"phone": "01012345678", "city": "Cairo"}),
    (["Email or phone", "Email", "Confirm email", "Your email"],
     {"email": "demo@example.org", "phone": "01012345678"}),
]
for labels, profile in examples:
    fields = [dict(id=str(i), label=label, type="text") for i, label in enumerate(labels)]
    for row in build_plan(fields, profile, {}):
        rank = row["ranking"]
        if not rank["available"]:
            raise SystemExit("MiniLM unavailable. Run python -m app.neural and check FILLO_EMBEDDINGS.")
        print(row["label"], "->", row["key"], "| ANN cosine", rank["ann"],
              "|", rank["method"], "| fuzzy", row["certainty"] if "fuzzy" in row else "n/a",
              "|", row["status"])
    print()
