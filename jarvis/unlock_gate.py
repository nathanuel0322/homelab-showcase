"""Excerpt from Jarvis's voice client (jarvis_voice.py, about 4,500 lines) on the Raspberry Pi.

How a spoken "unlock the door" gets handled. Names are placeholders, and the service address
comes from the environment here instead of being hard-coded. Helpers like current_site, named,
wav_bytes, INTERCOM and confirm live elsewhere in the client, so this file doesn't run on its own.
"""
import json
import os
import re
import sys
import urllib.request

GPU_HOST = os.environ["JARVIS_GPU_HOST"]
SPEAKER_URL = f"http://{GPU_HOST}:10400"  # the speaker ID service (speaker_id.py)

# UNLOCK_VOICES is a second check before unlocking: only these may unlock (keeps out visitors
# and the TV). Not real security on its own: a recording or a good imitation passes, so the
# spoken yes stays too, and away from home voice unlock is off entirely (unlock_away).
UNLOCK_VOICES = {"Adult A", "Adult B"}  # fixed here, never learned by voice

# Unlocking asks "are you sure?" first and only goes ahead on a spoken yes. Broad on purpose
# ("on lock" is how Whisper sometimes hears "unlock"); a false alarm only costs one question.
# "Turn off the lock" also unlocks. Yes/no questions ("is the door unlocked?") don't ask.
UNLOCK = re.compile(r"^(?!\W*(is|are|was|were|did)\b).*(\b(un ?lock|on lock|disarm)|\bopen\b.*\b(door|lock)|"
                    r"\bturn(ed)? off\b.*\block)", re.IGNORECASE)


def identify_speaker(wav: bytes) -> str | None:
    """A name, "unknown" (people are enrolled but none matched), or None (nobody enrolled, or the
    service is down). Never raises: the question goes ahead without a name."""
    try:
        req = urllib.request.Request(f"{SPEAKER_URL}/identify", data=wav)
        with urllib.request.urlopen(req, timeout=3) as r:
            found = json.load(r)
    except Exception as e:
        print(f"  (speaker-id: {e})", file=sys.stderr)
        return None
    if not found["scores"]:
        return None
    return found["name"] or "unknown"


def unlock_away() -> str | None:
    """Away from home (or not sure), no voice unlock of the home locks: the refusal, else None."""
    if current_site()[0] != "home":
        return "I can't unlock or open anything back home by voice from here. Use the Home Assistant app on your phone."
    return None


def unlock_voice_refusal(voice: str | None) -> str | None:
    """After the spoken yes: None if this voice may unlock, else what to say."""
    if voice in UNLOCK_VOICES:
        return None
    said = ("I can't check your voice right now, so I'll leave it locked. " if voice is None else
            "Sorry, your voice can't unlock the doors, so I'll leave it locked. " if named(voice) else
            "Sorry, I don't recognise your voice, so I'll leave it locked. ")
    return said + "You can unlock it in the Home Assistant app."


# Inside the turn handler, after Whisper returns `text` and before anything reaches Home Assistant.
# Lightly restructured into a function for this excerpt; in the client it runs inline.
def gate_unlock(text: str, pcm: bytes, confirm, rate: int, width: int, channels: int) -> str | None:
    """None if the unlock may go ahead to Home Assistant, else the refusal Jarvis speaks."""
    if not UNLOCK.search(text) or INTERCOM.match(text):  # "tell the kitchen to open the door" is a message
        return None
    refused = unlock_away()  # away from home: refused before the "are you sure?"
    if not refused:
        ok, answer = confirm("Are you sure you want me to unlock it?")
        refused = None if ok else "Okay, I'll leave it locked."
        if ok:  # the question plus the yes: long enough for a voiceprint even when each is short
            refused = unlock_voice_refusal(identify_speaker(wav_bytes(pcm + answer, rate, width, channels)))
    return refused
