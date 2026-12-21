# SecondBrain framework

SecondBrain is a Git-free personal knowledge and operational vault. Its portable Markdown contracts and Python tools support independently selected roles. Core provides Digital TeamMate (DTM), Knowledge, Daily Notes, Projects, Work and the wiki; Coding, Writing, Research and Documents are optional capability modules, each requiring only Core. You supply the harness, model and inference backend.

Install the framework into a vault with `python3 install.py --vault /path/to/vault`, optionally adding modules with `--modules coding,writing`. The default Core-only installation is a fully functioning SecondBrain. See [installation](docs/installation.md), [architecture](docs/architecture.md) and [operations](docs/operations.md).

## Onboard an agent harness

SecondBrain's role contracts, governance, portable skills and tools are the source of truth. Rather than maintaining a separate installation guide for every harness, use an agent in the chosen harness to integrate those definitions with its native capabilities. No particular harness or model is required.

1. Provision your chosen harness and execution environment.
2. Give it access to the vault, your chosen inference providers and appropriate execution permissions.
3. Start a session and provide the onboarding prompt below. Supply any environment-specific details the agent needs separately, without putting credentials in the prompt or vault.
4. The agent assesses and integrates SecondBrain using the harness's native capabilities.
5. Review its validation results, limitations and instructions for using each specialist. A limitation in one capability need not prevent use of other validated capabilities; resolve or consciously accept any genuine core blocker before relying on the affected requirement.

### Reusable onboarding prompt

```text
Integrate this existing SecondBrain framework with the agent harness and execution environment available in this session.

Read and understand the relevant framework documentation, shared governance, role definitions and contracts, portable skills, and tooling. Select an appropriate role explicitly as required by the governance. Respect privacy boundaries and read only the material needed for this assignment.

Assess the harness's native capabilities against the framework's requirements. Configure the installed specialist roles using their existing canonical definitions; do not duplicate or redefine their responsibilities. Expose the existing portable skills using native harness capabilities. Reinforce governance through native permissions and enforcement mechanisms wherever supported, rather than relying solely on model compliance. Explain the limits of those controls, including any ways that command execution or other tools could bypass them.

Preserve guarded interfaces, particularly Daily Note mutations: only an explicitly selected DTM session may perform them, except for the scheduled mechanical rollover, and DTM must use its guarded commands rather than direct file operations. Preserve existing human approval and publication boundaries. Do not modify live Daily Notes during testing or execute the Daily Rollover automation.

Identify and install missing runtime dependencies where authorised; report anything you cannot install or verify. Address platform-specific configuration without unnecessarily changing portable framework components. Keep harness-specific configuration separate from harness-independent definitions wherever possible, and preserve compatibility with other harnesses and existing automations. Do not change their configuration without explicit authorisation.

Ensure reusable integration configuration is appropriately represented in the sanitised framework export and installer, subject to the framework's publication rules. Never include credentials or personal data. Do not publish framework changes or operate the external framework checkout unless authorised by the applicable governance.

Validate the integration with synthetic fixtures, temporary workspaces and non-destructive tests. Do not repeat acceptance tests the human has already confirmed, and do not run extensive model or infrastructure evaluations. Distinguish validated capabilities from untested capabilities, failed tests and unsupported requirements. A limitation in one specialist capability does not automatically block other successfully integrated capabilities, but clearly report genuine blockers affecting core framework requirements.

Report the configuration and dependency changes, enforcement boundaries, results and outstanding limitations. Explain how to instantiate and interact with each specialist agent in this harness.

This is an integration exercise, not an architectural redesign. Move quickly, prefer native functionality and straightforward configuration, and avoid unnecessary custom adapters, duplicated definitions, autonomous learning or changes to agent responsibilities.
```

The human controls promotions and publication. The live vault is not a Git repository; public framework extraction uses an explicit allowlist. See [publication](docs/publication.md).
