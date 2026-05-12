# Outline Skills (Experimental)

> [!WARNING]
> This repository is experimental. Use at your own risk. Please provide feedback in the [Discussions](https://github.com/OutlineFoundation/outline-skills/discussions) tab.

AI skills that enable people to use [Outline](https://www.getoutline.com/), including deploying and managing Outline server, using their AI agents.

## Install

This repository is packaged to be installed as a plugin or extension across multiple AI agent ecosystems.

### Codex / General Agent Skills

To install via `npx skills` runner:

```bash
npx skills add https://github.com/OutlineFoundation/outline-skills
```

### Claude Code

To install as a Claude Code plugin, run inside your interactive Claude Code session:

```shell
/plugin install https://github.com/OutlineFoundation/outline-skills
```

### Gemini CLI

To install as a native Gemini CLI extension, run in your terminal:

```bash
gemini extensions install https://github.com/OutlineFoundation/outline-skills
```

## Skills

| Skill | Description |
|-------|-------------|
| [outline-deploy-do](skills/outline-deploy-do/SKILL.md) | Deploy an Outline VPN server to DigitalOcean |
