# SecondBrain framework

SecondBrain is a Git-free personal knowledge and operational vault. Its portable Markdown contracts and Python tools support six independently selected roles: Digital TeamMate (DTM), Knowledge, Coding, Writing, Research and Documents. You supply the harness, model and inference backend.

Install the framework into a vault with `python3 install.py --vault /path/to/vault`. Open it in a harness with filesystem and command access. Ask the harness to read `AGENTS.md` and the contract of the chosen role; for example, “Read `AGENTS.md` and `DTM.md`, then start a DTM session for today.” See [installation](docs/installation.md), [architecture](docs/architecture.md) and [operations](docs/operations.md).

The human controls promotions and publication. The live vault is not a Git repository; public framework extraction uses an explicit allowlist. See [publication](docs/publication.md).
