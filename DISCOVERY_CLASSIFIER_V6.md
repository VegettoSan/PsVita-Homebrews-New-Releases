# Discovery classifier V6 — multilingual purpose pilot

This branch extends V5 without changing publication eligibility, official taxonomy, package validation or client. It supports explicit purpose phrases in English, Spanish, Portuguese, French, Italian, German and Russian plus limited Japanese and Chinese vocabulary. Coverage is deliberately partial, not translation or language detection. New categories resolve only missing V5 results when one canonical category has explicit evidence; V5 ambiguous/target review stays unchanged. Existing suggestions are retained and empty subcategories can be enriched when evidence agrees. Explicit translated headings stop the opening README scan. Negative and dependency clauses do not supply new evidence.

No upstream requests, dependency additions or catalog changes. Existing bounded category revision recovery runs again only after normal integration. The V5 name corroboration remains for compatibility. Future work: multilingual source/release evidence, offline corpus metrics, similarity and more languages; don't integrate until tests and offline candidate comparison pass.

Run: python -m unittest discover -s tests -p 'test_discovery_*.py' -v
