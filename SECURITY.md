# Security and sensitive engineering data

## Report privately

Contact the repository owner through an established private channel. Use GitHub private vulnerability reporting if enabled. For suspected exposure of project or plant data, also follow the affected organization's incident process. Avoid public issues or pull requests containing sensitive details.

Include the revision, runtime profile, command, expected and observed outcomes, impact and a sanitized reproduction. Keep credentials, live addresses, customer files and personal data out of examples. Arrange a protected transfer with the owner if originals are needed.

## Operating boundaries

- Run reviewed inputs as an unprivileged user in a dedicated workspace. Isolate unfamiliar files, restrict network access and set CPU, memory, disk and time limits. Python tools and advisory locks assume trusted local writers. They provide no tenant isolation.
- Treat CAD files, PDFs, video, PLC projects, spreadsheets and simulation cases as data. Inspect embedded code, external references, plugins, compiler hooks and native dependencies before opening or executing them. Import untrusted CSV fields as text.
- Keep the installation read-only during studies. Use approved package sources, hash-locked dependencies and reviewed native binaries. Separate installation from solver jobs and keep controller testing offline.
- Store engineering records under access control. Preserve independent digests and contracts. Hash matching detects differences relative to a trusted baseline. It cannot authenticate an approver or validate a model.
- Keep production settings, customer data and backups separate from the source. Review the distribution file list and supplier data rights before sharing.

## Respond to a discrepancy

Pause affected handoffs. Preserve the original run, source files, access history and available digest in restricted storage. Identify dependent decisions, notify their owners through approved channels and investigate from a clean installation. Escalate suspected credential exposure to the responsible administrator. Reproduce on new paths and record the authorized resolution. Follow [recovery](docs/release.md) before reopening reviews.

## Agent workspaces

The optional MCP server uses local standard I/O. Launch it with a restricted user and a dedicated trusted workspace. Protect the client configuration and interpreter from modification by the agent. The input digest permits a specific snapshot to run. It does not authenticate the author of those inputs or replace OS isolation. Treat the whole workspace as readable by the client. Do not place secrets, linked paths or other projects inside it. The server does not protect against a malicious local process racing file operations. Use isolated workers, resource limits and independent record storage for untrusted workloads.

Keep `.workbench/`, migration backups and machine-specific MCP settings out of shared version control. Install locked dependencies from approved sources and follow the [signed release procedure](docs/release.md#verify-signed-provenance). Signatures cover published software. Project review receipts need separate protection.
