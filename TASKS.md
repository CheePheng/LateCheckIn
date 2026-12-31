# Tasks

What works, what was decided and why, and what is next. Newest decisions first.

## Works

- The world: twelve homes, 292 notes, 25 bookings, sixteen night rules.
- The agent, its workers, the three n8n workflows, the stand-ins, and all of it in Docker.
- Three exams, their grader, and the plain chatbot as the opponent.
- The page. It plays recordings first, and then the real desk, which runs in the browser.

## Next

- Nothing is planned. If an answer turns out to be wrong, repair it, and say on the page that the desk has changed since the last exam.

## Decisions

- **The third exam is the last one.** After the first two, the desk was repaired. A fourth one would only be asked until the number is nice.
- **Whoever has seen gas, fire or somebody hurt is never overruled.** A second look once said that a home with an induction plate has no
  gas, while it smelled of gas. An alarm too many costs Farah an hour of sleep. One too few can cost a life.
- **A form stands under every question.** The model was trained to see the form that it has to fill in, but the server only enforces it.
  Without it, the model wanted to write something else, was forced onto a random choice, and offered a bakery to somebody whose door didn't
  close. The chatbot had the same fault, and got the same repair.
- **Two quick looks, and a slow one if they don't agree.** One look at everything with more time to think wasn't better, only slower.
- **Notes are named by their headings, not by numbers.** The model mixed up 12-01 and T-12.
- **Nobody gets through before n8n is ready** (`deploy/nginx.conf`). While n8n starts, it says "200" to every message for a moment, and then
  "404" for some seconds. Hostaway takes both as final, so a guest who writes in those seconds would never be heard. Now Nginx asks n8n
  first, and the desk only believes that an errand is done if n8n says so (`nightdesk/errands.py`).
- **A step is saved in one go, or not at all.** What a step had found out was saved one thing after the other. In a rehearsal of the night, a
  worker died in the middle of that. A third of a step counted as a whole one, nothing came after it, and one of 120 guests never got an
  answer. Every test had passed, because they all killed the desk between two steps. Now one cuts the wire to Redis before every single
  command (`tests/test_worker.py`). With the old code, 41 of 133 cuts ended badly.
- **Plugs are pulled at random** (`tests/night.py`). First the workers were killed in turns, one every ten seconds. Then a step of sixteen
  seconds could never be finished: whoever took it over was always one of the next to die. The desk did what it does when nothing works: it
  called Farah after a minute. But nobody pulls plugs to a rhythm like that.
- **An AI that writes nonsense is a test, too** (`tests/test_nonsense.py`). It found an empty answer that would have gone out, and a password
  that the check let through.
- **The AI reads and writes, code decides.** A model that has the rules in its prompt follows them most of the time. A door code needs
  every time.
- **The exam came first.** Somebody who has never seen the agent wrote it, and its hash is in the history before the agent is.
