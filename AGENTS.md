This repository has AI skills that enable people to use Outline, including deploying and managing Outline server, using their AI agents.

## Skills

| Skill | Description |
|-------|-------------|
| [outline-deploy-do](skills/outline-deploy-do/SKILL.md) | Deploy an Outline VPN server to DigitalOcean |

## Extension & Plugin Packaging

This repository is packaged as a Codex plugin via [.codex-plugin/plugin.json](.codex-plugin/plugin.json), a Gemini CLI extension via [gemini-extension.json](gemini-extension.json), and a Claude Code plugin via [.claude-plugin/plugin.json](.claude-plugin/plugin.json). Keep all manifests synchronized and up to date when skills are added, removed, renamed, or when plugin-level metadata, capabilities, default prompts, or exposed skill behavior changes.

## Conventions

For every skill created, add a DESIGN.md file explaining its design. Before committing any change to a SKILL.md, read the corresponding DESIGN.md and update it to reflect any changes to how the skill works or why it works that way.

This repository uses AGENTS.md, not CLAUDE.md.

Never `git commit` or `push` without the user explicit consent.
When committing work co-created with AI, include a GitHub-recognized `Co-authored-by: Name <email>` trailer for the AI collaborator to give visibility to AI-aided code on GitHub.
Never commit to `main`. Work on a branch and send a PR.
