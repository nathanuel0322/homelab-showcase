# Homelab and Jarvis voice robot

I run a 5-node Proxmox cluster at home out of old laptops and small PCs. It hosts Home Assistant, Frigate, local LLM and speech services, and family photo sync. On top of it I built Jarvis, a Raspberry Pi voice robot with a fully local speech pipeline.

I operate the whole thing through Claude Code under a written rulebook. Most of the rules came from real incidents.

The real config repos stay private because they hold network details. This repo is the sanitized version: the architecture, the rules, and a few code excerpts. Addresses, hostnames, names and secrets are all removed.

## Architecture

```mermaid
flowchart LR
    me["Me, off-site<br/>(phone or laptop)"]
    web["Home Assistant app<br/>(family phones)"]

    me -->|"Tailscale (WireGuard)"| tsr
    web -->|"HTTPS"| cft
    cft --> ha

    subgraph cluster["Proxmox VE cluster: 5 nodes, quorum 3"]
        direction TB
        subgraph t14["ThinkPad T14 (critical node)"]
            ha["Home Assistant OS (VM)"]
            dns["AdGuard DNS (LXC)"]
            cft["Cloudflare Tunnel (LXC)"]
        end
        subgraph tiny["ThinkCentre Tiny"]
            photos["Immich + Seafile<br/>photos and files (VM)"]
            frigate["Frigate NVR (LXC)"]
        end
        subgraph gpu["Alienware, GTX 1070"]
            brain["GPU LXC: Ollama, Whisper,<br/>Piper, speaker ID"]
            pbs["Proxmox Backup Server"]
        end
        subgraph acer["Acer laptop"]
            home["Homepage dashboard (LXC)"]
            tsr["Tailscale subnet router (LXC)"]
        end
        subgraph mba["MacBook Air"]
            kuma["Uptime Kuma (LXC)"]
        end
    end

    jarvis["Jarvis (Raspberry Pi 4)"]
    jarvis -->|"speech to text, voice, speaker ID"| brain
    jarvis -->|"conversation API"| ha
    frigate -->|"events"| ha
    pbs -.->|"nightly snapshots"| cluster
    kuma -.->|"health checks"| cluster
```

## The cluster

| Node | Role |
| --- | --- |
| ThinkPad T14 | The critical node. Home Assistant, DNS and the Cloudflare Tunnel. Touched last and only with a plan. |
| ThinkCentre Tiny | Family photo and file sync (Immich, Seafile) and Frigate. |
| Alienware with a GTX 1070 | GPU container for the local LLM and speech services, plus Proxmox Backup Server. |
| Acer laptop | Homepage dashboard and the Tailscale subnet router. |
| MacBook Air | Uptime Kuma monitoring. |

- **Proxmox VE 9** with 5 nodes and a quorum of 3. Services run in VMs and LXC containers. Docker only runs inside guests, never on a host.
- **Laptops as servers.** Smart plugs in Home Assistant hold the laptop batteries between 50% and 80%, so the batteries act as a small UPS without wearing out.
- **Monitoring.** Uptime Kuma watches the services and nodes. A push monitor goes red if any guest is missing last night's backup.

## Backups

- **Proxmox Backup Server** takes nightly snapshots of every guest. I tested a restore after setting it up.
- The photo VM also gets a file-level backup each night, and Home Assistant backs itself up to Google Drive.
- The rest is single-site today. An off-site copy is the next step on the list.

## Access

Nothing for admin or home services is port-forwarded, and the Proxmox web UI is never exposed. I reach the cluster over **Tailscale**, through a subnet router. The Home Assistant app on family phones goes through a **Cloudflare Tunnel**, which makes an outbound connection, so no inbound port is needed. DNS filtering through AdGuard is opt-in per device.

## Services

- **Home Assistant** runs the house: lights, climate, locks, presence and notifications. Jarvis talks to it through its conversation API.
- **Frigate** records the cameras and does person detection and face recognition. Its events feed Home Assistant automations, like doorbell announcements.
- **Local LLM.** Ollama serves a small vision model (gemma3 4B) on the GTX 1070. It answers Jarvis when the cloud model can't and describes camera snapshots.
- **Local speech.** Whisper for speech to text, Piper for text to speech, and a SpeechBrain ECAPA service for speaker recognition. All three speak the Wyoming protocol or plain HTTP on the LAN.
- **Immich and Seafile** for family photo backup and shared files.

## How I run it with Claude Code

Claude Code works on the cluster over SSH from a Mac on the LAN, with its own SSH key that I can revoke on its own. A `CLAUDE.md` file holds the inventory and a set of ground rules it reads every session. The short version:

1. **Read-only first.** Every task starts with inspection. Claude says what it's about to change and why before it changes anything.
2. **Back up before any change.** Snapshot the guest, take a Home Assistant backup, or copy the config file to a dated `.bak` first.
3. **Name the exact target for anything destructive.** Wiping a disk or destroying a guest needs an explicit yes from me in chat, with the disk ID, size and current contents, or the guest ID and name, shown first.
4. **Never break a remote node's network without a way back.** Network edits over SSH need a scheduled rollback in place (`at now + 5 min`), or me standing next to the machine.
5. **Only one node down at a time.** Check that all 5 nodes are up and quorate before and after any reboot.

Permission prompts stay on. Deny rules like "block `wipefs`" don't catch `ssh node wipefs ...`, so the approval prompt is the real guard. I read the exact disk ID or VM ID before I approve.

The full sanitized rulebook is in [docs/operating-rulebook.md](docs/operating-rulebook.md).

### Lessons that became rules

- **Quorum loss.** Two laptop nodes ran on smart plugs that limit charging. The plugs' cloud service went down while they were off, both laptops drained, and the cluster lost quorum overnight. Home Assistant went down with it. That's where the one-node-at-a-time rule and the quorum check came from.
- **Stale `/etc/hosts` entries.** Old addresses left in hosts files ended up in the cluster's corosync config and broke node joins. Now every node's hosts file must list all five nodes on the current subnet, and corosync edits go through a temp file with a version bump.
- **A full disk from Docker.** Pulling the Ollama and CUDA Whisper images filled a 16 GB root filesystem because the new containerd image store keeps two copies of each layer. Docker's data now lives on a separate mount that is excluded from backups.

## Jarvis

Jarvis is a Raspberry Pi 4 robot with a ReSpeaker mic HAT, a speaker, a camera, status LEDs and two round LCD eyes, in a 3D-printed body I designed in OpenSCAD. The Pi is a thin client. The heavy work happens on the cluster's GPU node.

### The speech pipeline

```mermaid
sequenceDiagram
    participant U as Person
    participant Pi as Jarvis (Pi)
    participant GPU as GPU LXC
    participant HA as Home Assistant
    participant LLM as Claude Haiku / gemma3

    U->>Pi: "Hey Jarvis, ..."
    Note over Pi: openWakeWord + Silero VAD<br/>run on the Pi
    Pi->>GPU: audio to Whisper (STT)
    Pi->>GPU: same audio to speaker ID
    GPU-->>Pi: text + who is talking
    Pi->>HA: try the conversation API first
    alt Home Assistant handled it
        HA-->>Pi: spoken answer
    else chat
        Pi->>LLM: stream the reply
        LLM-->>Pi: text, sentence by sentence
    end
    Pi->>GPU: each sentence to Piper (TTS)
    GPU-->>Pi: audio
    Pi->>U: speaks while the next sentence renders
```

- **Speech stays local.** The wake word, end-of-speech detection, speech to text, text to speech and speaker recognition all run on the Pi or the GPU node. A sound classifier (YAMNet) also runs on the Pi to catch smoke alarms and breaking glass, so that audio never leaves it.
- **The reply model.** Chat replies stream from Claude Haiku for speed. If the cloud call fails before the first word, the local gemma3 model on Ollama answers instead.
- **Streaming.** Each finished sentence goes to Piper while the next one is still being written. That brought first audio down to about 1.3 to 1.5 seconds after the question ends.
- **Home Assistant first.** Every request goes to Home Assistant's conversation API before chat. If a command fails, Jarvis says Home Assistant's error instead of letting the chat model claim it did something.
- **It fails gracefully.** If the GPU node is down, Jarvis plays cached clips instead of going silent. Uptime Kuma watches the Pi and every service it depends on.

### Sensitive actions: unlocking a door

Unlocking goes through a layered gate in the client:

1. A broad intent match catches "unlock", "open the door" and common mishearings. Yes/no questions like "is the door unlocked?" don't trigger it.
2. If Jarvis is away from home, voice unlock is refused outright.
3. Jarvis asks "Are you sure?" and needs a spoken yes.
4. The question plus the yes are voiceprinted together. The voice must match one of the adults allowed to unlock. Other enrolled voices can't.
5. If speaker ID is down or unsure, it fails closed and points to the Home Assistant app.

Voice ID is a filter, not authentication. A recording or a good imitation could pass, which is why the spoken confirmation stays, and the phone app is the real way in.

Excerpts:

- [jarvis/unlock_gate.py](jarvis/unlock_gate.py): the gate above.
- [jarvis/speaker_id.py](jarvis/speaker_id.py): how the speaker ID service matches a voice.

### Other things it does

- Morning brief with weather, the drive to work and calendar, the first time it hears each person that day.
- Home Assistant automations can make it talk, like doorbell announcements with a camera description when Frigate sees a person.
- Timers, reminders and per-person memory ("remember that ..."), stored only on the Pi.
- "How's the lab?" reads Uptime Kuma and backup age and reports what's down.

## Stack

`Proxmox VE` `Linux` `LXC` `Docker` `Proxmox Backup Server` `Tailscale` `Cloudflare Tunnel` `Home Assistant` `Frigate` `Ollama` `Whisper` `Piper` `SpeechBrain` `Python` `Raspberry Pi` `OpenSCAD` `Claude Code`
