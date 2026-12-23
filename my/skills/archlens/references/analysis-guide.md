# Analysis guide

What to find for each section, and where to look. "Specific" means that a new engineer could act on it.

## 1. Project Overview
Goal and the problem it solves; users and consumers (people and systems); primary output; what is in scope and what is clearly not.
**Look in:** README, package descriptions, routes, UI texts, API specifications.

## 2. Tech Stack
Languages, runtimes, frameworks, libraries, data stores, development and CI tools. For each: version, and its purpose **here**, not in general. List the libraries that shape the design, not every small one.
**Look in:** manifests, lock files, Dockerfiles, `.tool-versions`, linter and formatter settings, CI workflows.

## 3. Repository Structure
Every top-level folder and the important ones below it: path, role, entry point. Say which are generated or vendored.

## 4. Architecture
- **Level 1, context:** the system, its users and every external system.
- **Level 2, containers:** each thing that runs or stores data: technology, responsibility, how it talks to the others (protocol, sync or async, port), and how it scales or keeps state.
- **Level 3, components:** only for the critical containers.
- **Level 4, code:** only for the one to three parts that are hardest to understand or most costly to break.
- **Cross-cutting:** login and permissions, configuration, logging and monitoring, caching, concurrency and transactions.
- **Decisions and trade-offs:** what was chosen, what it costs, and the evidence (ADRs, comments, commit messages).

## 5. Third-Party Components & Integration Points
Everything outside this repository that it calls, or that calls it: APIs, SaaS, databases, queues, internal services. For each: purpose, direction, protocol, the file where the call is made, the operations used, login method, timeout, retry, and what happens when it is down.
Also list the APIs this system offers: route or topic, handler, who may call it.
**Look for:** HTTP clients, SDK imports, connection strings, webhooks, base URLs in configuration.

## 6. Data Flow
- **Primary flow:** the main reason the system exists, step by step with function names.
- **Secondary flows:** other regular ones, such as sync jobs, reports and admin.
- **Critical flows:** where a mistake costs money, data or security. Note the transaction limits and whether a step can safely run twice.
- **Error flows:** where errors are caught, retried, dropped, logged or shown, and what state is left behind.
- **Data models:** the main entities, keys, relations, where each is stored, who owns it, how long it is kept, and which fields are personal data.

## 7. Cloud Infrastructure & Deployment
Environments, resources with their sizes, how a release reaches production, rollback, network (public and private parts, ports, inbound and outbound rules), security boundaries (identity, roles, secret storage, encryption), scaling, backups and monitoring.
**Look in:** Terraform, Bicep, CloudFormation, Helm, Kubernetes files, compose files, CI deploy jobs.
Settings made by hand in a cloud console are not in the repository. Ask about them in section 11.

## 8. Design Patterns & Conventions
Patterns really used, each with one example link and why it is there. Naming, layering, error handling, testing and API conventions. Constraints: rules that must not be broken, such as "no database call outside `repo/`". Point out where the code breaks its own convention.

## 9. Build, Run & Scripts
Prerequisites with versions; commands for setup, run, test, lint, build and release, each with its source; every script and its purpose; every environment variable: name, purpose, required or not, default, where it is read.
**Find variables in the code**, not only in `.env.example`: `process.env`, `os.environ`, `getenv`, `System.getenv`, configuration binding.

## 10. Dependencies & Environment
- Which internal modules depend on which, including circular ones.
- Direct runtime dependencies: exact version, purpose, how they are pinned and updated.
- What the running system needs: operating system, runtime, memory, network access, services, certificates.
- Risks that the files show: unpinned, abandoned or duplicated packages. Do not claim that something is outdated or vulnerable without a source.
- Differences between local, test and production.

## 11. Open Questions
Ask when the code is ambiguous, contradicts the documentation, looks unfinished or unused, or depends on something outside the repository. Ask what only a person can know. Do not ask what more reading would answer. Most important first.
