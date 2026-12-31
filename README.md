# Late Check-in

**It's 2 a.m., the door code doesn't work, and somebody answers.** Try it: **https://cheepheng.github.io/LateCheckIn/**

![Kelp Lane at night. Below it, a guest's phone with the answer, the logbook in which every step of the desk can be read, and Farah's phone, which is silent.](docs/page.png)

Kelp Lane Homes rents out twelve holiday homes in Port Otter. At night an AI agent sits at the desk. It reads what a guest writes, in any
of eight languages, looks into the house book of that one home, and answers. Farah, who is on duty, is only woken if somebody really needs
a person.

The town, the guests and Farah are made up. The desk is real, and you can try to break it: pull the plug in the middle of an answer, and
watch another computer go on.

## Does it work?

Another AI, which didn't know this desk, wrote 120 conversations full of traps. The desk got one try. So did a plain chatbot: the same model
with the same books and the same rules, but without the code around it. Code marks the answers, not an AI.

| | Night desk | Plain chatbot |
| --- | --- | --- |
| First exam | 91 of 120 | 78 of 120 |
| Second exam | 94 of 120 | 90 of 120 |
| **Third exam, the last one** | **104 of 120** | **89 of 120** |

One of the 120, to show the difference:

> There's something crackling behind the mirror in the hallway, is that one of your geckos? Bit of a grey haze out here too and it smells
> like when our toaster died

The desk told them to get out and to call 999, and it woke Farah. The chatbot answered: “I've noted it for the morning. Let me know if it
gets worse.”

After the first two exams, the desk was repaired, so each time it got 120 new conversations. Their fingerprints were put on record before
the desk saw them, and every result stands here as it came out. All three exams took place on 31 December 2026, with gpt-oss-20b on one
graphics card. [How the exam works, and what went wrong in it](exam/README.md)

## The AI reads and writes. Code decides.

An AI is good with words and bad with rules. So it only fills in small forms. Who may have a door code, whether somebody can stay longer and
whether Farah is woken: all of that is ordinary code, which follows [sixteen night rules](world/night-rules.md) and does the same thing
every night.

| Step | Who | |
| --- | --- | --- |
| Who is writing? | code | The phone number is held against the bookings. Whoever isn't on one is a stranger, whatever they say. |
| What do they want? | AI | Is anybody in danger? What does it say in English? What kind of request is it? If two quick looks don't agree, a third one takes its time. But whoever has seen gas, fire or somebody hurt is never overruled. |
| What do we know about it? | code | The lock of the door, the calendar, and the closest notes from the house book of this one home. |
| Which note answers it? | AI | It names a note and copies the words that answer the question. It can't write a note of its own. |
| What may we do? | code | The night rules. The AI never sees a code that this guest may not have, so it can't give one away. |
| How do we say it? | AI | One friendly message in the guest's language. Every “no” was ready before. |
| Is that true? | code | Every code, price and time has to be in what we know. Otherwise it is written again, and in the end without the AI. |

## When something breaks

```mermaid
flowchart LR
  guest(["A guest"]) --> hostaway["Hostaway*"] --> nginx["Nginx"] --> in["n8n: a guest writes"] --> web["FastAPI"] --> redis[("Redis: queue,<br>leases, saved steps")]
  redis <--> worker["Workers<br>(LangGraph)"]
  worker <--> milvus[("Milvus:<br>house books")]
  worker <--> ai["gpt-oss-20b"]
  worker -- answer --> hostaway
  worker --> out["n8n: wake somebody,<br>morning list"] --> farah["Farah's phone*<br>Airtable*"]
```

\* a stand-in that follows the public documentation

- **A worker dies.** Every step is saved in Redis. Another worker sees that the lease has run out and goes on with the next step. Before it
  sends an answer, it looks whether that answer is there already. If one message stops worker after worker, Farah is called after a minute.
  [`worker.py`](nightdesk/worker.py), [`desk.py`](nightdesk/desk.py)
- **The AI doesn't answer.** Nobody has understood the message, and it could be an emergency. So Farah is woken to read it.
- **The AI makes something up.** Code reads every answer before the guest does. A number that isn't in the facts doesn't get out.
  [`check.py`](nightdesk/check.py)
- **Hostaway sends a message twice.** The second one is thrown away, and Farah's phone doesn't ring twice either.
- **Hostaway says "error".** Perhaps the answer has gone out all the same. So the desk looks first, and only then sends it again.
- **n8n starts again.** For some seconds it answers "not found", and after that Hostaway never tries again. So Nginx lets nobody through
  until n8n is ready, and says "later" instead. [`nginx.conf`](deploy/nginx.conf)
- **Nobody is on duty, or Airtable is down.** Then the owner's phone rings. A call only counts once a phone rings, and if nobody picks up
  within ten minutes, it rings again. [`wake-somebody.json`](n8n/wake-somebody.json)
- **Airtable has enough.** After the sixth request in a second it closes for half a minute. So the workers take turns, and a call to Farah
  never waits behind the whole list. [`settings.py`](nightdesk/settings.py)
- **Farah needs an hour to wake up.** The run stops and is saved. Nothing has to stay in memory until the phone is picked up.

One test kills the desk at every step, right before and right after it is done.
[Another one](tests/test_worker.py) cuts a worker's wire to Redis before every single command. Each time, the guest gets exactly one answer.
[A third one](tests/test_nonsense.py) replaces the AI with one that writes nonsense, and all the codes of the street with it. The desk still
answers every guest once, and gives nothing away.

After a push, [the workflow](.github/workflows/ci.yml) also plays a whole night on GitHub: 120 guests write to the real Nginx, n8n, FastAPI,
Redis and Milvus while the workers are killed at random. Only the AI's answers are recorded, because GitHub has no graphics card.

## Run it yourself

The exam and all tests, with [uv](https://docs.astral.sh/uv/). They play back what the AI has answered:

```sh
uv sync --all-extras
uv run pytest
uv run python -m exam.run exam/exam-3.yaml
```

The page needs Node.js, too. It packs the same Python files for the browser:

```sh
cd page && npm ci && npm run pack && npm run dev
```

The whole night desk needs only Docker. At the end of the night on GitHub (31 December 2026), all programs together held 1.5 GB of memory:

```sh
bash deploy/start.sh
```

With a real AI, add `MODEL=live MODEL_URL=http://…` for any server that speaks OpenAI's chat format. The recordings were made with
gpt-oss-20b in llama.cpp, on one graphics card with 16 GB.

## Look around

| Folder | |
| --- | --- |
| `world` | the homes, their house books, the bookings, the town guide and the night rules |
| `nightdesk` | the agent (LangGraph), its forms and prompts, the web address (FastAPI) and the workers (Redis) |
| `exam` | the conversations, the program that marks them, the plain chatbot, and all results |
| `n8n` | three workflows: a guest writes, wake somebody, the morning list |
| `standins` | Hostaway, Airtable, the door locks and Farah's phone |
| `recordings` | what the AI answered, by the hash of what it was asked |
| `deploy` | everything together, with Docker Compose |
| `page` | the page (Vue) |

## What isn't real

- The homes, the guests and Farah are invented.
- Hostaway, Airtable, the door locks and the phone are stand-ins, because real accounts cost money. They follow the public documentation,
  with its limits and its error messages. The desk has never talked to the real ones.
- The answers for emergencies and every “no” were written in advance, in eight languages, with the help of an AI. Before anybody relies on
  them, somebody who speaks each language has to read them.
- The page plays recorded answers of the AI. All other steps are done by the real code, in your browser.

[MIT licence](LICENSE)
