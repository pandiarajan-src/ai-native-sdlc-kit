# Document template

Copy everything below the line. Keep the `##` headings exactly. Replace each `{{...}}`, and add rows, diagrams and `###` headings as needed. Remove the parts of a table that do not apply. Short sentences, tables for lists, diagrams for relations.

---

# Architecture: {{project name}}

> {{One or two sentences: what it is and who it is for.}}

| | |
| --- | --- |
| **Generated** | {{DD Month YYYY}} by Archlens, {{initial or update}} run |
| **Commit** | `{{short id}}` on `{{branch}}` |
| **Coverage** | {{What was read in full, what in part, what was not analysed}} |
| **Open questions** | {{number}} open, see [section 11](#11-open-questions) |

**The five things to know first**

1. {{The most important fact for someone new, with a link to its section}}

## 1. Project Overview

- **Goal:** {{...}}
- **Users and consumers:** {{who, and what they use it for}}
- **Primary output:** {{...}}
- **In scope:** {{...}}
- **Out of scope:** {{...}}

## 2. Tech Stack

### Core technologies

| Technology | Version | Purpose here | Source |
| --- | --- | --- | --- |
| {{...}} | {{...}} | {{...}} | {{[file](../path)}} |

### Key frameworks and libraries

{{Same table}}

### Development and CI tooling

{{Same table}}

## 3. Repository Structure

| Path | Role | Start reading at |
| --- | --- | --- |
| `{{src/}}` | {{...}} | {{[file](../path)}} |

## 4. Architecture

### Level 1: System context

{{Diagram c4-context, then what it shows in two or three sentences}}

### Level 2: Containers

{{Diagram c4-container}}

| Container | Technology | Responsibility | State and scaling | Source |
| --- | --- | --- | --- | --- |

| From | To | What and how | Sync or async | Source |
| --- | --- | --- | --- | --- |

### Level 3: Components of {{critical container}}

{{Diagram c4-component and a table of the components}}

### Level 4: {{critical code}}

{{Diagram c4-code and why this part matters}}

### Cross-cutting concerns

| Concern | How it is done | Source |
| --- | --- | --- |

### Decisions and trade-offs

| Decision | Why | What it costs | Evidence |
| --- | --- | --- | --- |

## 5. Third-Party Components & Integration Points

### Systems we call

| System | Purpose | Operations and protocol | Called from | Login | Timeout and retry | If it is down |
| --- | --- | --- | --- | --- | --- | --- |

### Interfaces we offer

| Route, command or topic | What it does | Handler | Who may call it |
| --- | --- | --- | --- |

## 6. Data Flow

### Primary flow: {{name}}

{{Diagram flow-primary, then numbered steps with function names and links}}

### Secondary flows

### Critical flows

### Error flows

| Failure | Where it is caught | What the user sees | What state is left |
| --- | --- | --- | --- |

### Data models

{{Diagram data-model}}

| Entity | Stored in | Owner | Kept for | Personal data |
| --- | --- | --- | --- | --- |

## 7. Cloud Infrastructure & Deployment

{{Diagram deployment}}

### Resources and environments

### Release and rollback

### Network and security boundaries

## 8. Design Patterns & Conventions

| Pattern or convention | Where | Why |
| --- | --- | --- |

### Constraints

## 9. Build, Run & Scripts

### Prerequisites

### Commands

| Task | Command | Source |
| --- | --- | --- |

### Environment variables

| Name | Purpose | Required | Default | Read in |
| --- | --- | --- | --- | --- |

## 10. Dependencies & Environment

### Internal dependencies

### Runtime dependencies

### Runtime environment

### Risks

## 11. Open Questions

Write your answer after **Answer:** and run `/archlens update`. The answer then moves into the document.

### Q1: {{question}}

- **Why it matters:** {{...}}
- **What the code shows:** {{evidence with links}}
- **Best guess:** {{...}}
- **Affects:** {{sections}}
- **Answer:**
- **Status:** Open

## Changelog

| Date | Commit | Mode | Sections | What changed |
| --- | --- | --- | --- | --- |
| {{YYYY-MM-DD}} | `{{short id}}` | {{initial}} | All | First version |
