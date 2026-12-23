# Diagram guide

All diagrams are Mermaid blocks inside the document, so GitHub and most editors show them without extra files.

## Which diagrams

Put the marker on the line above the block, for example `<!-- diagram: c4-context -->`.

| Marker | Section | Shows | Mermaid type |
| --- | --- | --- | --- |
| `c4-context` | 4 | Level 1: the system, users, external systems | `flowchart` |
| `c4-container` | 4 | Level 2: everything that runs or stores data | `flowchart` |
| `c4-component` | 4 | Level 3: inside a critical container | `flowchart` |
| `c4-code` | 4 | Level 4: a critical part of the code | `classDiagram`, `flowchart` or `stateDiagram-v2` |
| `flow-primary` | 6 | The main flow | `sequenceDiagram` |
| `flow-critical` | 6 | The riskiest flow, if it is not the primary one | `sequenceDiagram` |
| `flow-error` | 6 | What happens on failure | `sequenceDiagram` or `flowchart` |
| `data-model` | 6 | Entities and relations | `erDiagram` |
| `deployment` | 7 | Resources, networks, security boundaries | `flowchart` |

- `c4-context` and `c4-container` are always required. Any other one may be skipped with a real reason in `archlens.json`.
- Need more than one of a kind? Add a suffix: `c4-component-billing`, `flow-secondary-refund`.
- Draw C4 with `flowchart`, not with Mermaid's own C4 types: their layout becomes unreadable with many arrows.

## Writing them

```mermaid
flowchart TB
    customer(["Customer<br/>[Person]"]):::person
    subgraph shop["Shop [Software System]"]
        web["Web App<br/>[Container: React 19]<br/>Shows and collects orders"]:::container
        api["Order API<br/>[Container: FastAPI]<br/>Checks and stores orders"]:::container
        db[("Orders DB<br/>[Container: PostgreSQL 17]")]:::container
    end
    stripe["Stripe<br/>[External System]"]:::external

    customer -->|"orders, HTTPS"| web
    web -->|"JSON over HTTPS"| api
    api -->|"SQL, port 5432"| db
    api -->|"creates payment, HTTPS"| stripe

    classDef person fill:#08427b,stroke:#052e56,color:#ffffff
    classDef container fill:#1168bd,stroke:#0b4884,color:#ffffff
    classDef external fill:#686868,stroke:#4d4d4d,color:#ffffff
```

- Put every label in double quotes, on nodes, subgraphs and arrows.
- Node names use letters, digits and `_` only. Never name one `end`.
- Declare every node once with its label, and put spaces around arrows.
- In sequence diagrams declare every `participant` or `actor` first. No `;` in messages.
- Every arrow says what happens and how, never just "uses".
- At most about 15 nodes. Split it when it is bigger.
- Use the same name for the same thing in every diagram, table and text.

## Validating them

**1. Evidence.** In `archlens.json` list for each node the files that prove it exists. The check compares these with the diagram, in both directions.

**2. Syntax.** `archlens.py check` finds common mistakes. Only a real renderer proves that a diagram draws:

```
python3 SKILL_DIR/scripts/archlens.py check --render
```

This needs `mmdc` (Mermaid CLI). If it is missing, ask the user once whether to install it: `npm install -g @mermaid-js/mermaid-cli`, which also downloads a browser. If they say no, carry on and state in checklist item C9 and in your report that the diagrams were not rendered.

**3. Correctness.** Go through every arrow and open the code where it starts:

- Does the call exist, in this direction, with this protocol?
- Is anything missing? Each integration in section 5 is in `c4-context` or `c4-container`, and each data store is in `c4-container`.
- Do the steps in each sequence follow the order in the code, including what happens on an error?
- Do names and numbers match the text and the tables?
