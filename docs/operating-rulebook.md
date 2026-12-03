# Operating rulebook (sanitized excerpt)

This is the "ground rules" section of the `CLAUDE.md` that Claude Code reads at the start of every session on my homelab. Addresses, hostnames, guest IDs and file paths are removed. The wording is otherwise close to the real file.

Claude Code runs on a Mac on the LAN, never inside the cluster. If it broke a node's network while running on that node, it would cut off its own access.

## Ground rules (read every session)

1. **Quorum: only one node down at a time.** There are 5 nodes and quorum is 3. Before any reboot, shutdown, network change or cable work on a node, `pvecm status` must show all 5 nodes and `Quorate: Yes`. Afterwards, wait until it is back to 5 and quorate before you touch another node. (Two laptop nodes once dropped at the same time. Quorum was lost and Home Assistant went down.)
2. **The node that runs Home Assistant is the critical one.** It also runs DNS and the Cloudflare Tunnel. If it goes down, the laptop charge-limit automations freeze in whatever state they were in, and a laptop node can drain and power off. Treat any reboot or network change on it as high-risk. Ask first, and do it last.
3. **Never break a remote node's network without a way back.** One node's NIC has a known hang bug. Don't restart networking or edit `/etc/network/interfaces` over SSH unless a rollback is in place, such as a scheduled revert (`at now + 5 min`), or unless I am physically there.
4. **Destructive operations need an explicit "yes" in chat, and you must name the exact target.** For disks, show `/dev/disk/by-id/...`, the size and the current contents (`lsblk -f`, `blkid`). For guests, show the VM or container ID and the name. This covers `mkfs`, `wipefs`, partition writes, `dd`, `zpool create/destroy`, `qm/pct destroy`, `pvecm delnode`, `rm -rf` outside scratch dirs, `fstab` edits and `corosync.conf` edits.
5. **Back up before you change anything.**
   - Guests: take a `qm snapshot` / `pct snapshot` if the storage supports it. Otherwise run `vzdump` to local storage.
   - Home Assistant: also take a Home Assistant backup first.
   - Host config files: copy to `<file>.bak-YYYYMMDD` before editing.
6. **No Docker on Proxmox hosts.** Services go in VMs or LXC containers.
7. **Don't manage Home Assistant from the host.** Home Assistant OS is an appliance. Changes go through Home Assistant itself or its MCP server.
8. **Secrets stay out of chat and out of the repo.** Don't `cat` files that hold passwords or tokens. Refer to secrets by location, not by value. To check one, use `grep -c` or show only its length.
9. **`corosync.conf` edits** go only through the cluster file system, using a temp file and `mv`, with `config_version` bumped. Always ask first.
10. **`/etc/hosts` must stay consistent.** All five nodes list all five nodes on the current subnet. Leftover addresses from an old subnet broke the cluster once.
11. **Family-facing services:** ask before restarting Home Assistant, the photo and file VM, or Frigate.
12. **Work style:** start with read-only inspection. Say what you're about to change and why, in a line or two. At the end of each task, list what changed (files, services, guests, packages) and update this file and the docs.

## Setup notes that go with it

- **A dedicated SSH key for Claude Code.** I can revoke its access alone by deleting one line from `authorized_keys`. I type each node's root password myself, once, and never give it to Claude.
- **Keep the default "ask" permission mode.** Every command goes over `ssh`, so a deny rule like "block `wipefs`" won't catch `ssh node wipefs ...`. The approval prompt is the real safety net. For anything destructive, I read the exact disk ID or guest ID before I approve.
- **The first session was read-only.** Claude did a full inventory with no installs or config changes, filled in every unknown in `CLAUDE.md`, and proposed the diff before any fixes started.
- **Git tracks `CLAUDE.md`**, so every edit Claude makes to its own rules has a history.
