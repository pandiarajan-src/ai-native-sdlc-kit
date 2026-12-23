# Quality checklist

Confirm each item by looking again at the document and the code. Record one line of proof for each under `checklist` in `archlens.json`. "Yes" or "done" is not proof. If an item does not apply, write why. If it fails, fix the document first.

## Coverage
- **C1** Every top-level folder is in section 3 with its role.
- **C2** Every entry point (route, command, job, consumer, schedule) is in the document.
- **C3** Every external system called in the code is in section 5 and in a C4 diagram.
- **C4** Every environment variable read in the code is in section 9.
- **C5** What was not analysed, or only partly, is stated at the top of the document.

## Correctness
- **C6** Take ten facts from different sections, more from the critical parts, and open their source. All ten are right. If one is wrong, fix it and check that whole section.
- **C7** Versions match the lock files. Commands match the scripts and CI files.
- **C8** Every arrow in every diagram was compared with the code (step 3 of the diagram guide).
- **C9** All diagrams were rendered with `check --render`, or the proof says why not.
- **C10** Names, numbers and technologies are the same in text, tables and diagrams.

## Honesty
- **C11** Every "(inferred)" has an open question, and no guess is written as a fact.
- **C12** No password, key, token or personal data is in either file.

## Usefulness
- **C13** The document alone answers these, or an open question covers them:
  1. What happens, step by step, in the main use case?
  2. Where do I start to add a new endpoint, job or screen?
  3. What breaks if each external system is down?
  4. Where is each kind of data stored, and which of it is personal?
  5. Who may call what, and where is that checked?
  6. How does a change reach production, and how is it rolled back?
  7. How do I run and test it on my machine?
  8. Which parts are the riskiest to change, and why?
- **C14** No sentence would fit any other project just as well. Such filler is removed.
- **C15** In update mode: parts that did not change are word for word the same, and the Changelog has a new row. In initial mode: the Changelog has its first row.
