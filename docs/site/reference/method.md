# Method and selection formats

A new report may keep EUR in `caption` while an older one still uses `subtitle`. When the export drops EUR, first locate the promise that covers older files. Then find the practice selected to check it, the files the installation actually uses and the observations from the exporter. Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 use the following version 1 formats.

## Method TOML

`graphvon.method.load_method(path)` reads UTF-8. `parse_method(text)` checks the complete document in memory. This minimal example deliberately leaves a required operation without a practice.

```toml
version = 1

[sources.request]
revision = "report-instructions-4"
owner = "report owner"

[requirements.currency]
source = "request"
condition = "Export EUR from previously saved reports."
scopes = ["reports"]
operations = ["export"]
applies = "required"
reason = "Analysts still open earlier files."
acceptor = "analyst"
revisit = "The file format or exporter changes."
```

Use the approved revision for each source. `requires` names prerequisites. `shared` names constraints that the practice must also list in `preserves`. Match `state_owner` wherever the requirement names one. `applies` can be `required`, `excluded`, `unknown` or `conflict`. A documented exclusion cannot satisfy a prerequisite.

A `practices` entry names its requirement and source, decision, view, consumer, owner, mechanism, string version, mode and check. One `selected` practice must cover each required condition. `proposed` and `alternative` leave the choice open. A cycle or broken reference raises `MethodError`. A well-formed document can still leave an operation held.

## Installation JSON

An explicit `--profile` chooses the material and integrations to install. The default method path is `.graphvon/method.toml`. For example, this selection requests the Codex integration with the default skills and templates. It selects neither Git event.

```json
{"version": 1, "handlers": {}, "codex": true, "documents": []}
```

Omitting `handlers` selects both supplied events by default. Use `null` for a supplied event or an object with the reviewed `sha256` of an existing equivalent. Omitted `skills` and `templates` select defaults. Empty maps select none. For an [additional project role](../integrate/index.md#roles), supply its relative `path` and `sha256`. A guide template alone leaves staged document checks unspecified. Use `documents` for paths and headings.

## Facts and assessment

With the TOML above saved as `reports.toml`, this read-only example supplies the source revision and no implementation evidence.

```python
from graphvon.method import Facts, load_method, resolve

method = load_method("reports.toml")
facts = Facts({"request": "report-instructions-4"}, {}, {}, {})
result = resolve(method, "reports", facts)
print(result.held)
print(result.results["currency"].holds)
```

Expect `export` to be held. In a real check supply `Facts(sources, mechanisms, subjects, evidence)`. Each `Evidence` records the basis, outcome, assessor, observation and limits. Look for explicit membership in `available`. An unlisted operation has no decision.

To catch a missing requirement, pass [independently established requirements](../method/index.md#independent-obligations) as `expected` and reviews as `assessments`. Each `Assessment` binds the subject and exact evidence to an outcome, assessor and reason. This comparison uses its own basis. Reassess prerequisites first. If both the working method and the independent inventory omit older reports, even a successful comparison misses that promise. Have the owner [review the practice](../method/practices.md).
