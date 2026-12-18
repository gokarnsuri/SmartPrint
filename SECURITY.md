# Trusted home networks only

Anyone who can reach the family page can submit jobs. HTTP does not encrypt documents, sessions or passwords. Use a unique password. Avoid shared devices for remembered logins. Never forward these ports to the internet.

TCP 9100 has only a source address check. Leave it off unless required. Keep the Pi and its document parsers updated. Use a dedicated unprivileged account.

Treat configuration, credentials, database files, print spool, QR codes and logs as private. Keep backups outside the repository. Review staged changes before pushing. Report issues privately to the maintainer with sensitive values removed.
