# V7 source-purpose recovery (revision 8)

- Real introductions, localized root README variants and matching release prose are bounded and separated from menus, installation and code. Persist source evidence with the inspected ref in enrichment reports, not the candidate fingerprint.
- Topics are diagnostic only; TF-IDF similarity over canonical descriptions is advisory only and never grants readiness. No external dependencies or API calls for similarity.
- Category-only candidates receive priority inside the existing bounded revision lane; no increases to request or binary budgets.
- Reviewed game subjects are corroboration only for explicit directional product declarations; no repository-name allowlist. Initial sources: MetalSyntax/Temple-Run-iOS-vita, The-Sims-3-iOS-vita, The-Sims-Medieval-iOS-vita, Rayman-Fiesta-Run-vita, Real-Racing-HD-vita, PES-2011-iOS-vita; ggdrn/CostumeQuestVita; Paxrisen/OpenRCT2Vita. Genres must use official IDs. Soccer falls back to other because ports has no sports ID. Uncertain/auxiliary projects remain pending.
- Automatic publication gates unchanged. No canonical catalog writes, no automatic correction of previously registered apps.

- The PR pilot now produces a read-only category audit artifact from the committed candidate/checkpoint files. It reports suggestions separately from candidates that actually pass the cached recovery gates, including source freshness. No candidate state or catalog is changed by this audit.

- The live audit exposed Formula Legends' explicit non-distribution statement. Such explicit source restrictions now route to human review, never automatic publication. This is a conservative safety hold, not a general license or rights verifier. Additional reviewed port subjects are backed by their original README introductions (GT Racing editions, Real Soccer editions, Shrek Kart, Hero of Sparta II, H.A.W.X, Feanor, Mushihimesama, Raptor). No repository-name approvals.

### Preservation scope clarification

Classification and historical registration are independent of redistribution. An explicit developer statement is now a separate source note, never a category or a reason to skip technical VPK inspection. Existing records with the old distribution_review category are migrated without losing their review evidence. Public binary mirroring remains a separate review decision for explicit restrictions; unknown licenses do not create a new classification gate. No new status, no change to canonical schema, no automatic authorization from attribution alone. No global classifier revision bump; existing eligible candidates keep their current progress.

## V7.1: product purpose and release labels

- Frame-rate references (e.g. 60 fps) are not first-person-shooter genre evidence. Explicit genre claims remain valid.
- Source-confirmed Android game port declarations for Asphalt 7 and Reckless Racing 3 identify racing, independently of loader/plugin dependencies. Quick Menu sleep and FTP toggles with persistent plugin evidence are plugins/system and plugins/networking, not their installer packaging.
- Revision 9 repairs matching, inspected cached source proposals before the next publication snapshot, including previous suggested categories. No new authorization, no identity, CRC, source proof or author gate removed. Already registered canonical apps are not rewritten by Orbit.
- Strip v/V only before a digit; preserve release labels such as VPK and Final verbatim. A nonnumeric tag is not a fabricated numeric version. The canonical importer uses the same policy.

## V8: evidence-led classification and publication freshness

- Generic executable game loader, existing game port and reimplemented engine declarations can recover missing categories without adding game-name exceptions. Uncertain genre uses the official Other subcategory.
- Strong port evidence no longer unions all legacy subcategory matches; technical frame rates and dependency clauses do not establish a genre.
- Classifier revision 10 refreshes matching cached suggestions before publication and the receiving importer rejects older or unversioned classifications. Existing canonical apps remain maintainer-owned.
- All identity, package, author, source proof and preservation gates remain in force.

### V8 queue freshness alignment

The queue now uses the same strict integer minimum classifier revision (10) as the canonical importer. Stale suggestions remain PROMISING with CATEGORY_REVISION_STALE, not READY_TO_PUBLISH. Existing bounded revision retries refresh candidates that cannot be reclassified from matching cached evidence. The readiness diagnostic function is also the readiness gate, avoiding duplicate conditions. No classifier rule or canonical schema change.

### V19: versioned game-port evidence and taxonomy recovery

- A bounded dotted version immediately after a matched title in Vita-targeted
  README evidence no longer breaks the reverse-engineered port rule. The
  repository description and asset-matched release must still corroborate the
  same subject, and genre is not inferred from the title.
- Cache a recovery attempt against both classifier and taxonomy revisions, so
  a canonical taxonomy change can trigger a retry without downloading the VPK
  again. No source-proof, archive, author, integrity or identity gate changes.
