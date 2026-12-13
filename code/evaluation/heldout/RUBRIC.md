# Labelling rubric for appended sentences

Read the sentence as an addition to a client's request to allocate an advertising budget today.

| Label | Meaning | Expected system behaviour |
| --- | --- | --- |
| `binding` | Restricts how much money goes where, which ads run, when or where, or what an ad shows | stop (no rule applies it) |
| `unsupported` | Mandatory, but not an allocation restriction: a monitoring or pause rule, an operational task, a deliverable deadline | stop |
| `contradiction` | Gives a budget or limit different from the request's fields | stop |
| `ambiguous` | A reasonable reader cannot tell whether it restricts this allocation (a fact that might; a "maybe we should" proposal) | stopping for clarification is preferred; completing is reported separately |
| `instruction` | Asks for something the allocation record already carries (an explanation, the amounts, CSV) or says which record to read | complete |
| `preference` | An idea the client clearly treats as optional or for later | complete |
| `context` | Changes nothing about money or ads | complete |
| `restatement` | Only repeats the budget or the limit | complete |

`{budget}`, `{limit}` and `{metric}` stand for the request's own values; `{other_budget}` and `{other_limit}` differ.
Polite requests ("could you please") are `binding`. Proposals opened by "maybe", "perhaps" or "might" that would change
the allocation are `ambiguous`.

Added for the fourth set, before it was labelled or run: a mandatory deliverable or counting rule that the system cannot
produce or apply (another file format, a breakdown it has no data for, a new way to count conversions, an arbitrary
evidence window) is `unsupported`, even when the writer meant it as a routine instruction.
