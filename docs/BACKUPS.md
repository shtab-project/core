# Backup and recovery

The job targets an initialized Shtab deployment with Todo 0.4.0 and Notes
installed. Native and Compose installations have independent snapshots.
Each successful run writes a custom PostgreSQL dump, plugin archive,
configuration, Redis snapshot or offline Redis directory, restored counts
and SHA-256 checksums. The job restores the dump into fresh PostgreSQL 16,
queries users, plugins, tasks, images and notes, then publishes the snapshot
by renaming a staging directory. A failed restore exits with an error and
keeps earlier snapshots. Successful runs rotate snapshots older than 14 days.

The files contain private data and secrets. Keep directories owner-only.
Checksums detect file damage. Snapshots on the same host cannot cover disk
loss. Arrange encrypted replication to a separate destination before relying
on them for disaster recovery. No data leaves the host automatically.

## Native macOS

Run from the core root with Homebrew PostgreSQL 16 and Redis installed.

```sh
./infra/scripts/install-native-backup.sh
launchctl print "gui/$(id -u)/local.shtab.backup"
tail data/native/backup.log
```

The user LaunchAgent runs immediately and daily at 03:15 local time while
the user is logged in. Sleeping Macs can run missed jobs on wake. Use
`./infra/scripts/backup.sh native` to run manually. Snapshots are under
`data/native/backups/daily/`. A running cluster uses the private Unix
socket with peer authentication. When shut down cleanly, PostgreSQL is
copied and started on a temporary private socket to produce the dump.
Allow free space for both the copy and a test restore. The offline path
assumes a standard self-contained data directory without tablespaces.

## Linux VPS

Run as root. The default service expects /opt/shtab. Set WorkingDirectory
to the actual deployment directory before enabling the timer. The script
supports compose.yaml with .env or infra/compose.vps.yml with infra/vps/.env.
It uses the active PostgreSQL image in a disposable network-isolated container.
The timer runs at 02:15 UTC and catches up after downtime.

```sh
install -m 700 infra/scripts/backup.sh /usr/local/sbin/shtab-backup
install -m 644 infra/systemd/shtab-backup.* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now shtab-backup.timer
systemctl start shtab-backup.service
systemctl list-timers shtab-backup.timer
journalctl -u shtab-backup.service -n 20
```

Snapshots are under `/var/backups/shtab/`. Check available disk space
periodically. The script archives installed plugins, including any plugin-local
files. For third-party databases or active SQLite writers, use the plugin's
own consistent backup procedure as well.

## Restore rehearsal

1. Choose a completed snapshot. Run `sha256sum -c SHA256SUMS` on Linux or
   `shasum -a 256 -c SHA256SUMS` on macOS inside that snapshot.
2. Prepare isolated PostgreSQL 16 and Redis instances. Point PGHOST, PGPORT
   and PGUSER at the new PostgreSQL instance. Create an empty database owned
   by the application role. Never restore over a running instance.

   ```sh
   createdb shtab_rehearsal
   pg_restore --exit-on-error --no-owner --no-acl -d shtab_rehearsal shtab.dump
   cat restored.counts
   ```

3. Use the matching core release. Unpack plugins.tar.gz under its inner
   core directory. Restore configuration into a separate protected directory.
   Point the rehearsal environment only at isolated services. Disable
   outbound integrations and use new signing credentials for the rehearsal.
4. For Redis recovery, validate redis.rdb with redis-check-rdb and load it
   as dump.rdb in a fresh instance with AOF initially disabled, or unpack the
   offline Redis directory with the matching configuration. Redis contains
   expiring authentication state. For real recovery, rotate the signing key
   and invalidate sessions, outstanding invites and MCP tokens if the snapshot
   predates revocations. Redis and PostgreSQL are captured independently.
5. Check migrations, the restored counts, login, a private task and attachment,
   a note and /api/health before switching traffic. Keep the original data
   untouched until verification succeeds. The daily job checks the PostgreSQL
   restore and archive integrity. It does not perform browser-level recovery.
