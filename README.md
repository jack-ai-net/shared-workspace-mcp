# Studio Hub MCP

One shared workspace for ChatGPT, Claude and any other MCP client. Finish a discussion in one app, say
"hand this over", and continue it in another without copying anything.

| Tool | What it does |
|---|---|
| `save_handoff` | Saves the summary, decisions, next steps and files. Never replaces an earlier handoff |
| `get_handoff` | Gets the latest handoff, or an earlier one |
| `list_projects` | Lists projects, the most recently handed over first |
| `search` | Searches file names and text, in Arabic and English |
| `read_file` | Reads a text file or lists a folder |
| `archive_project` | Moves a finished project to `.trash`, out of lists and searches |
| `restore_project` | Brings an archived project back |

Every top-level folder of the workspace is a project. Handoffs are Markdown files in `<project>/handoffs/`,
so you can open the workspace folder as an Obsidian vault.

## Install

```bash
cp .env.example .env     # then set STUDIO_HUB_TOKEN
mkdir -p workspace
docker compose up -d --build
```

Without Docker: `STUDIO_HUB_TOKEN=… STUDIO_HUB_ROOT=./workspace uv run studio-hub`

## Connect

Put the token in the `STUDIO_HUB_TOKEN` environment variable of the app that connects.

Claude Code:

```bash
claude mcp add --transport http studio-hub http://127.0.0.1:8050/mcp --header "Authorization: Bearer $STUDIO_HUB_TOKEN"
```

ChatGPT desktop app and Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.studio-hub]
url = "http://127.0.0.1:8050/mcp"
bearer_token_env_var = "STUDIO_HUB_TOKEN"
```

Apps that only sign in with OAuth, such as claude.ai and ChatGPT on the web, cannot connect yet.

## Security

- Everyone with the token can read the whole workspace and add handoffs. They can also archive
  a project, which stays restorable for 30 days. There is no permanent delete, edit or shell tool.
- Hidden files, and names that suggest credentials (`.env`, `*.pem`, `*token*`, `*secret*`…), are never shown.
  This checks names, not contents: do not keep secrets in the workspace.
- For remote access, use HTTPS and set `STUDIO_HUB_ALLOWED_HOSTS`.

## Nightly cleanup and backup

Optional. `scripts/nightly.sh` deletes projects archived more than 30 days ago. With a bucket set, it then mirrors
the workspace to S3, where a deleted or changed file stays recoverable for 30 days.

1. Where the AWS CLI is signed in, run `scripts/setup-s3.sh <bucket> <region>`. It makes a private bucket and a user
   that can only back up to it.
2. Create an access key for that user and save it on the server in `aws/credentials`, readable only by you.
3. Set `STUDIO_HUB_S3_BUCKET` and `AWS_REGION` in `.env`.
4. Run it daily from cron: `30 3 * * * /path/to/studio-hub-mcp/scripts/nightly.sh >> /path/to/studio-hub-mcp/backup.log 2>&1`

## Test

```bash
uv run pytest
```
