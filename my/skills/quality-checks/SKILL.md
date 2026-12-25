---
name: quality-checks
description: Test strategy and the checks above unit tests. Use when choosing which tests a change needs, mapping tests to acceptance criteria, or writing integration, contract, security, load or performance tests and checking quality targets (NFR).
---

# Quality checks

A test is worth writing when it can fail for a reason that somebody cares about. Choose the **lowest level that can show that failure**, because lower tests are faster and point closer to the cause.

## Choose the level

| What could go wrong | Level | Details |
| --- | --- | --- |
| A rule, a calculation, an edge case | Unit | The test style of the repository |
| Parts that disagree: code and database, module and module, settings | Integration | "Integration tests" below |
| Our side and somebody else's side disagree about an interface | Contract | [contract.md](references/contract.md) |
| Somebody sees, changes or stops what they should not | Security | [security.md](references/security.md) |
| Right with one user, wrong or slow with many | Load | [load.md](references/load.md) |
| The whole path breaks for a user | End to end | One per Must story, for the good path only |

Read a details file only when you need that level.

**How much:** think of the risk, which is how likely it breaks times what it costs. Money, permissions, deleting data and anything that cannot be undone get the bad cases too. A label gets one test.

## Map before you write

One line per criterion and per target:

| Criterion | What proves it | Level | Test | Result |
| --- | --- | --- | --- | --- |

Then ask of each line:

- Would this test fail if the criterion were broken? If not, it proves nothing.
- Is the expected value taken from the requirement? A value copied from the output of the code only repeats the bug.
- Which values lie at the edge? Test just below, at and just above each limit, and for dates also the day change, the time zone and the end of the month.
- Does the same condition appear twice? Keep the lower level.

## Integration tests

- Use the real thing where the risk is: a real database of the same kind and version, with its real schema. A replacement in memory hides exactly the mistakes you are looking for.
- Replace only what you do not own or cannot start, at its edge.
- Each test makes its own data and can run alone, in any order, and twice.
- Cover once: a rolled-back write, a repeated message, two at the same time, the other side slow or down.

## Quality targets

| Kind | How to check it |
| --- | --- |
| Speed, throughput | [load.md](references/load.md) |
| Access, sensitive data | [security.md](references/security.md) |
| Availability | Stop one dependency during use. Watch what users see, and how long until it works again |
| Accessibility | An automatic checker, and then by hand with the keyboard only. A checker finds only a part of the problems |
| Keeping data | Restore a backup, or run the deletion job, and look at the result |
| Observability | Cause one failure, and find it in the logs without knowing where to look. No secrets or personal data in there |

A target without a number cannot be checked. Propose a number, and mark it as an assumption.

## Flaky tests

A test that fails now and then is a bug, in the test or in the product. Find the cause: time, order, shared data, waiting for a fixed time. Never repeat it until it is green. If it must be switched off, that is a person's decision and an open problem in the report.

## Ground rules

- **Run load and security tests only against a machine that is meant for it**, such as localhost or a named test environment. Other targets need a person who names them and says yes.
- Use the tools that the repository already has. A new one needs a person's yes.
- Every result needs the command and its output. Without them it is "not tested".
- Clean up what a test created, including started programs.
