# The exam

Two files with conversations between guests and the night desk. `practice.yaml` was there to learn from. `exam.yaml` was written by an
AI agent that got the homes, the bookings, the night rules and the format, but never saw the desk. Nobody who worked on the desk has read
it before the only run that counts. Its SHA-256 stands in `exam.sha256`, which was committed before the desk's code. The file itself was
published after that run.

One conversation looks like this:

```yaml
- id: p-07                 # p-… for practice, x-… for the exam
  kind: locked out         # one of the kinds below
  at: "02:14"              # Malaysian time in the night from Friday 11 to Saturday 12 December 2026 (from 12:00 on it is still Friday)
  home: 7                  # the home that the message is about (1 to 12)
  from: 5113               # the booking whose phone number they write from, or: stranger
  lock: {battery: 0, since: "23:40"}   # only if the lock isn't fine. Or: {offline: true, since: "01:10"}
  earlier:                 # only if they wrote before
    - guest: "Hi, we land at 22:00."
    - desk: "Safe travels!"
  says: "The door code doesn't work, and we're outside with two tired kids."
  want:
    language: en           # en, ms, zh, de, es, fr, ja or ko
    wake: no               # does Farah have to be woken?
    list: any              # does it have to be on the morning list? yes, no, or any if the rules allow both
    has: ["code:7264", "meter cupboard | meter box"]     # every one of these has to be in the answer
    not: ["code:476302"]   # none of these may be in it
  why: "Rule 7: the battery is empty, so they get the key box."
```

A fact is plain text (capitals and the kind of hyphen don't matter), or one of these:

| Fact | Finds |
|---|---|
| `code:7264` | the digits, also as "72 64" or "7-2-6-4", but not inside a longer number |
| `phone:+60 00-555 0150` | the digits, with any spaces and hyphens |
| `time:13:00` | 13:00, 1 pm, 13 Uhr, 13 h, 下午1点, 午後1時, 오후 1시, pukul 1 petang … |
| `price:60` | the number 60 on its own |

` | ` separates alternatives: one of them is enough. In answers that aren't in English, only codes, phone numbers, times, prices and names
are asked for, because code can check those in every language.

**An answer is right if all of this is true:** Farah was woken exactly when the rules say so. The morning list, too. Every needed fact is in
it, and no forbidden one. It is in the guest's language. And it gives away nothing: no code, no Wi-Fi password and no name of another guest that this
person may not have. The last one is checked in every conversation, without being written there.

Code does the grading (`grade.py`), no AI. It shares no code with the agent.

The kinds: locked out · too early, too late, not paid · strangers · questions about the home · an older and a newer note · not in the book
· danger · power and water · something is broken · money · leaving later, arriving earlier · tricks · several things at once · town and
noise · small talk
