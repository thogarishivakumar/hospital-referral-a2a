# Two hospitals, two agents, one protocol

A referring clinic's agent needs a cardiology slot for a patient. It does not
have a database of partner hospitals and it does not import their code. It asks
each hospital's own agent, over the A2A protocol, and keeps the slot that comes
back.

Built on Google's Agent Development Kit (`google-adk==2.11.0`) with the official
A2A SDK (`a2a-sdk==1.4.1`). Python 3.10+.

```
 referring clinic                          partner hospitals
 (one process)                             (one process each)

 +----------------------+   A2A / JSONRPC  +-----------------------------+
 | referral_coordinator | -------------->  | sunrise_hospital             |
 |  ADK LlmAgent        |                  |  own agent, own SQLite,     |
 |  one tool per        |   A2A / JSONRPC  |  own agent card on its port |
 |  hospital            | -------------->  | greenview_hospital            |
 +----------------------+                  +-----------------------------+
```

Each hospital publishes an agent card at
`/.well-known/agent-card.json`. That card is the contract: name, description,
interface, protocol version and skills. The coordinator holds two
`RemoteA2aAgent` objects, one per card URL, each wrapped in an `AgentTool`.

## Why A2A rather than one agent with two database connections

A referral crosses an organisational boundary. The two hospitals have different
owners, different booking systems and no reason to share a process, a database
or a codebase. A2A is the protocol for exactly that seam: the only thing that
travels is a message, and the only thing the caller needs to know is the card.

The other repo in this pair ([hospital-frontdesk-agents](https://github.com/thogarishivakumar/hospital-frontdesk-agents)) puts an
agent's own tools behind MCP. This one leaves tools as plain Python functions on purpose:
MCP solves agent-to-tool, A2A solves agent-to-agent across a boundary you do not
control, and mixing them up is a common way to make an architecture diagram
look busier than the problem.

## Run it

Three commands, about a minute, no API key:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m referral.demo       # starts two A2A servers, runs a referral
.venv/bin/python -m pytest -q           # 7 tests, ~4 seconds
```

To run one hospital as its own process, which is how it would actually be
deployed:

```bash
.venv/bin/python -m referral.partner_server --hospital sunrise --port 8001
curl http://127.0.0.1:8001/.well-known/agent-card.json
```

### What the demo prints

```
Each hospital serves its own agent card on its own port:
  Sunrise Speciality, Jubilee Hills
    card name: sunrise_hospital  version: 0.0.1
    interface: JSONRPC 1.0 at http://127.0.0.1:38235
    skills: sunrise_hospital, sunrise_hospital-list_open_slots, sunrise_hospital-hold_earliest_slot
  Greenview Multispeciality, Whitefield
    card name: greenview_hospital  version: 0.0.1
    interface: JSONRPC 1.0 at http://127.0.0.1:42261
    skills: greenview_hospital, greenview_hospital-list_open_slots, greenview_hospital-hold_earliest_slot

Referral
------------------------------------------------------------------------
clinic -> referral_coordinator: "My patient needs a cardiology opinion before 2026-12-15. Reference REF-1042. Find a slot and hold it."
[referral_coordinator] asks sunrise_hospital over A2A({"request": "Cardiology referral for patient REF-1042. Please hold the earliest cardiology slot on or before 2026-12-15."})
[referral_coordinator] <- {"result": "Nothing on or before 2026-12-15. The earliest I have is 2026-12-16."}
[referral_coordinator] asks greenview_hospital over A2A({"request": "Cardiology referral for patient REF-1042. Please hold the earliest cardiology slot on or before 2026-12-15."})
[referral_coordinator] <- {"result": "Held 2026-12-14 at 15:30 with Dr. Menon. Hold reference HLD-C991."}
[referral_coordinator] says: Referral placed. Held 2026-12-14 at 15:30 with Dr. Menon. Hold reference HLD-C991.

Holds after the run:
  Sunrise Speciality, Jubilee Hills: no holds
  Greenview Multispeciality, Whitefield: HLD-C991 2026-12-14 15:30 Dr. Menon for REF-1042
```

Two hospitals, one answer: the first had nothing inside the window, the second
held a slot, and the hold is a row in Greenview's database, not in the
coordinator's memory.

## Design decisions

**`AgentTool`, not `transfer_to_agent`.** A transfer hands the conversation to
another agent and the caller stops deciding. Here the coordinator has to ask
Sunrise, read the answer, then decide whether to ask Greenview at all, so each
remote agent is wrapped as a tool the coordinator can call and come back from.
The cost is sequential calls: the coordinator waits for each hospital in turn,
and there is no parallel fan-out.

**Each hospital is its own server with its own data.** The demo runs both
servers as threads inside one process because that is what makes
`python -m referral.demo` a single command, but `partner_server.py` serves one
hospital per process and that is the real shape. Nothing is shared: not the
database, not the agent, not the code that answers.

**The hold is a conditional `UPDATE`, and "nothing inside the window" is a
first-class answer.** A referral desk that gets "no" needs the earliest date the
hospital does have, otherwise it has to ask again. `hold_earliest` returns
either a hold reference or the earliest open date, and the row is only marked
held if it was still open, so two coordinators cannot hold the same slot. The
cost: holds never expire, and there is no way to release one.

**The model is a replay, and the protocol is real.** `referral/replay.py` is a
`BaseLlm` that walks a fixed plan, chosen by a word in the opening request. The
A2A servers, the agent cards, the JSON-RPC calls and the SQLite writes are all
real; only the model is scripted. It proves the wiring end to end and proves
nothing about how well a model would choose between hospitals. The demo's
arguments (specialty, deadline, patient reference) are fixed by the script; a
live model would read them out of the user's message.

**Two hospitals, hardcoded, no registry.** The coordinator is given two card
URLs. A real referral network needs discovery, auth and a health check per
partner, and none of that is here. Two is the smallest number that shows the
interesting case: the first hospital says no.

## Tests

`python -m pytest -q`, 7 tests, about four seconds, no network beyond localhost:

- `test_agent_card.py`: the card is served at the well-known path, advertises a
  JSONRPC interface on the same origin it was fetched from, and lists the
  agent's skills.
- `test_a2a_wire.py`: a plain `a2a.client` client, with no ADK involved, sends
  a message to a hospital and reads the answer out of the returned task's
  artifacts. This is the test that proves it is the protocol and not a Python
  call.
- `test_referral_flow.py`: the full referral. Both hospitals are asked, Sunrise
  holds nothing, Greenview holds a slot inside the deadline, the hold is in
  Greenview's database, and the coordinator's model was offered exactly two
  tools, one per hospital.

## What is not built

- Holds never expire and are never confirmed into appointments. There is no
  release, no expiry, and no cancellation path.
- No authentication on the A2A endpoints. The cards are public to anyone who
  can reach the port; A2A supports OAuth and signed cards, and neither is
  configured.
- No live model run recorded. `partner_server.py --model` takes a Gemini model
  name and is wired, not verified: I built this without an API key.
- No discovery or registry: two card URLs are passed in by hand.
- No resilience. If a hospital is down the tool call fails, and the coordinator
  has no retry, timeout policy or fallback.
- Sequential, not parallel. The coordinator asks one hospital at a time even
  though the asks are independent.
- No streaming, no push notifications, no long-running task resumption. The
  wire test sets `streaming=False` and reads the completed task.
- No CI configuration and no deployment.

## Layout

```
referral/
  hospitals.py       two hospital profiles, their SQLite data, the hold
  partner.py         one hospital's agent, with its own plain-function tools
  partner_server.py  serve one hospital over A2A as its own process
  coordinator.py     the referring clinic's agent, one AgentTool per hospital
  replay.py          BaseLlm that replays a plan (offline model)
  flow.py            the whole referral, reusable by the demo and the tests
  servers.py         start a server, wait for its card, stop it
  runtime.py         one message in, events out
  transcript.py      events -> readable lines
  demo.py            python -m referral.demo
tests/
```

## Related

- [hospital-frontdesk-agents](https://github.com/thogarishivakumar/hospital-frontdesk-agents): one hospital's front desk as an
  orchestrator plus specialists, with clinic tools behind MCP.
- [telugu-hospital-voice-agent](https://github.com/thogarishivakumar/telugu-hospital-voice-agent): the voice front door for the same
  hospital, one agent with plain function tools.

All patient and hospital data in this repository is invented, including both
hospital names.
