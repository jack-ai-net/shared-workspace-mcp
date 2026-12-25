# Shared Workspace MCP

**One shared workspace for ChatGPT, Claude and your other AI apps.**

Previously Studio Hub MCP. If you installed v0.1.0, see [Upgrading from v0.1.0](#upgrading-from-v010).

You plan something in ChatGPT, then want Claude to build it. Today that means copying the discussion across, and
copying the result back. Shared Workspace gives both apps the same folder on a server you control: one hands the work over,
the other picks it up.

```mermaid
flowchart LR
    A[ChatGPT desktop / Codex] -->|MCP| H[Shared Workspace]
    B[Claude] -->|MCP| H
    C[Other MCP clients] -->|MCP| H
    H --> W[(Your workspace folder)]
    W -.->|nightly, optional| S[(S3 backup)]
```

## How it feels

> **You, in ChatGPT:** Hand this over to shared-workspace as "spring campaign".
>
> **You, in Claude:** Continue "spring campaign" from shared-workspace.
>
> **You, back in ChatGPT:** What did Claude change in "spring campaign"?

A handoff holds the summary, the decisions with their reasons, the next steps and the related files. An app only sees
what was handed over, never the other app's chat.

## Features

- **Handoffs that are never overwritten.** Every save is a new file, so no app can erase another's work.
- **Plain files.** Each top-level folder is a project, and handoffs are Markdown. Open the folder in Obsidian or any editor.
- **Search in Arabic and English.** `خدمات` finds `الخدمات`, and `اسعار` finds `أسعار`.
- **Archive instead of delete.** An archived project can be restored for 30 days.
- **Optional S3 backup** that keeps deleted and changed files recoverable for 30 days.
- **Small.** One container, no database.

## How it compares

Notion and Google Drive are where people keep their work. Shared Workspace is where AI apps pass work to each other. It is a
bridge between them, not a replacement for either.

| | Shared Workspace | Notion | Google Drive | An AI app's own memory |
|---|---|---|---|---|
| **Made for** | Handing work between AI apps | Notes and team planning | Storing and sharing files | Remembering things about you |
| **Your data lives** | On your server | With Notion | With Google | With that app's provider |
| **Handoffs** | Built in: summary, decisions, next steps | You set up your own | You set up your own | Stay in that app |
| **Format** | A normal folder with Markdown | Notion pages | Files | Not files |

**Choose something else** if you need a visual editor, a mobile app or separate permissions for each person. Shared Workspace
has none of these, and you host it yourself.

## Tools

| Tool | What it does |
|---|---|
| `save_handoff` | Saves a handoff, and starts the project if it is new |
| `get_handoff` | Gets the latest handoff, or an earlier one |
| `list_projects` | Lists projects, the most recently handed over first |
| `search` | Searches file names and text files |
| `read_file` | Reads a text file or lists a folder |
| `archive_project` | Moves a finished project out of lists and searches |
| `restore_project` | Brings an archived project back |

Images, videos, PDFs and other binary files appear with their name and size. Their contents are not read.

## Quick start

You need Docker with Compose.

```bash
git clone https://github.com/jack-ai-net/shared-workspace-mcp.git
cd shared-workspace-mcp
sed "s/^SHARED_WORKSPACE_TOKEN=.*/SHARED_WORKSPACE_TOKEN=$(openssl rand -hex 32)/" .env.example > .env
chmod 600 .env
mkdir -p workspace
docker compose up -d --build
```

The server now answers at `http://127.0.0.1:8050/mcp`, on this machine only. On Linux, the workspace folder must be
writable by user ID 1000.

<details>
<summary>Run it without Docker</summary>

With [uv](https://docs.astral.sh/uv/) installed, after the `sed` and `mkdir` steps above:

```bash
SHARED_WORKSPACE_ROOT=./workspace uv run --env-file .env shared-workspace-mcp
```

</details>

## Connect your apps

Use the token from `.env`. For a remote server, replace the address with your own `https://…/mcp`.

**Claude Code**

```bash
claude mcp add --scope user --transport http shared-workspace http://127.0.0.1:8050/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

**ChatGPT desktop app and Codex**, in `~/.codex/config.toml`:

```toml
[mcp_servers.shared-workspace]
url = "http://127.0.0.1:8050/mcp"
http_headers = { Authorization = "Bearer YOUR_TOKEN" }
```

**Other MCP clients** work if they support Streamable HTTP and can send an `Authorization: Bearer` header. Clients that
can only sign in with OAuth are not supported yet.

Restart the app after connecting it.

## Settings

| Setting in `.env` | Default | Meaning |
|---|---|---|
| `SHARED_WORKSPACE_TOKEN` | none, required | Access token, at least 32 characters |
| `SHARED_WORKSPACE_FOLDER` | `./workspace` in `.env.example`, required | The one folder to share |
| `SHARED_WORKSPACE_PORT` | `8050` | Port on this machine |
| `SHARED_WORKSPACE_ALLOWED_HOSTS` | localhost only | Public host name when behind a proxy |
| `SHARED_WORKSPACE_S3_BUCKET` | none | Bucket for the nightly backup |
| `AWS_REGION` | none | Region of that bucket |

## Remote access

Put an HTTPS proxy in front, and set `SHARED_WORKSPACE_ALLOWED_HOSTS` to its host name. For nginx:

```nginx
location = /mcp {
    proxy_pass http://127.0.0.1:8050;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    proxy_buffering off;
}
```

## Nightly cleanup and backup

Optional. `scripts/nightly.sh` deletes projects archived more than 30 days ago. Without it, archived projects stay in
the workspace's `.trash` folder. With a bucket set, it then mirrors the workspace to S3.

1. Where the AWS CLI is signed in, run `scripts/setup-s3.sh <bucket> <region>`. It makes a private bucket and a user
   that can only back up to it.
2. Create an access key for that user and save it on the server in `aws/credentials`, readable only by you.
3. Set `SHARED_WORKSPACE_S3_BUCKET` and `AWS_REGION` in `.env`.
4. Run it daily from cron:
   `30 3 * * * /path/to/shared-workspace-mcp/scripts/nightly.sh >> /path/to/shared-workspace-mcp/backup.log 2>&1`

This is a backup, not an archive: a file deleted from the workspace also leaves S3 for good after 30 days.

## Upgrading from v0.1.0

v0.1.0 was called Studio Hub, and its names changed without aliases. Your projects, handoffs, access token, address,
S3 bucket and tool names stay the same.

| | v0.1.0 | Now |
|---|---|---|
| Package | `studio-hub-mcp` | `shared-workspace-mcp` |
| Command | `studio-hub` | `shared-workspace-mcp` |
| Python module | `studio_hub` | `shared_workspace_mcp` |
| Compose service | `studio-hub` | `shared-workspace` |
| Shared folder setting | `STUDIO_HUB_WORKSPACE` | `SHARED_WORKSPACE_FOLDER` |
| Other settings | `STUDIO_HUB_*` | `SHARED_WORKSPACE_*` |

In the folder you installed it in:

```bash
docker compose down
git pull
sed -i.bak -e 's/^STUDIO_HUB_WORKSPACE=/SHARED_WORKSPACE_FOLDER=/' -e 's/^STUDIO_HUB_/SHARED_WORKSPACE_/' .env && rm .env.bak
docker compose up -d --build
```

Stop the old version first, as above: its container has another name and would keep the port. If you skip the `sed`
step, the server and the nightly script stop with an error rather than run with missing settings.

Connected apps keep working as they are. The name `studio-hub` in their settings is only a label. To change it, remove
the old entry and [connect the app again](#connect-your-apps).

To go back, stop the server, run `git checkout v0.1.0`, reverse the names in `.env`, and start it again.

## Security

- **One token, full access.** Everyone with it can read the whole workspace, add handoffs and archive projects. There
  are no separate users yet.
- **No permanent delete, file editing or shell tool** is offered to the AI apps.
- **The container sees only the workspace folder.** It runs without root and with a read-only system.
- **Files whose names suggest credentials are never shown**, such as `.env`, `*.pem`, `*token*` and `*secret*`. This
  checks names, not contents, so keep secrets out of the workspace.
- **What an app reads goes to its provider.** Share only what you are happy to send to each one.

## Development

```bash
uv run pytest
```

`store.py` holds the files and projects, and `server.py` the MCP tools and the token check.

## License

[MIT](LICENSE). Built by [Sohaib Alslamat](https://github.com/sohepalslamat), founder of [JackAI](https://jack-ai.net).
