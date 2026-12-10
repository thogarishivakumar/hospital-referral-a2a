# Explainer: two hospital agents talking over A2A

Notes on what this repo is, why it is built this way, and what I say when
someone asks about it. Nothing here claims more than the code does.

## What it does, in four sentences

A referring clinic's agent has to find a cardiology slot for a patient at a
partner hospital. It has no partner database and imports none of their code, so
it asks each hospital's own agent over the A2A protocol. Each hospital runs its
own agent, on its own port, with its own agent card and its own SQLite file,
and the only thing that crosses between them is an A2A message. The first
hospital has nothing inside the deadline, the second holds a slot, and the
coordinator reports the hold reference it was given.

## Four decisions, and why

**1. A2A for the org boundary, plain functions inside.** The hospital's own
tools stay plain Python functions because the seam that matters is between two
organisations, not between an agent and its tools. The other repo in this pair
does the MCP version, so the two together show both seams. Mixing them into one
diagram makes the architecture look busier than the problem.

**2. `AgentTool` around each `RemoteA2aAgent`, not `transfer_to_agent`.** A
transfer hands control away, and then the coordinator cannot compare two
hospitals or decide whether to ask the second at all. Wrapping the remote agent
as a tool keeps the coordinator in the loop: it asks, reads, decides, asks
again. The cost is sequential calls and no fan-out.

**3. Each hospital is its own server with its own data and card.** That is the
whole point: no shared database, no shared process, and a published card as the
contract. In the demo both servers run as threads in one process so
`python -m referral.demo` is a single command; `partner_server.py` runs one per
process, which is the shape it would actually deploy in.

**4. A "no" is a useful answer.** `hold_earliest` returns either a hold
reference or the earliest date the hospital does have. A referral desk that
only hears "no" has to ask again; hearing "nothing before the 15th, earliest is
the 16th" lets it make a decision. The hold itself is a conditional `UPDATE`
(`WHERE status='open'`), so two coordinators cannot hold the same slot.

## Questions I expect, and the answer I would give

**"Why A2A at all? Why not just call their REST API?"**
If the partner exposes a normal API, call it. A2A is for when the partner wants
to keep its own agent, its own policy and its own reasoning, and expose that as
a service instead of an endpoint. The card tells you what it can do; the message
is natural language plus whatever context you send; the task carries the state.
Here it also means the two hospitals can be built, deployed and changed
independently, which a shared codebase would not allow.

**"What actually goes over the wire?"**
An agent card fetched from `/.well-known/agent-card.json` (name, description,
JSONRPC interface, protocol version, skills), then a JSON-RPC `message/send`
with a message id, a role and text parts. The reply comes back as a task with a
state and artifacts. `test_a2a_wire.py` does exactly that with a plain
`a2a.client` client and no ADK in the loop, and reads the answer out of the
task's artifacts.

**"Is the model real?"**
No. The demo and the tests use a replay model: a `BaseLlm` that walks a fixed
plan chosen by a word in the opening request. The A2A servers, the cards, the
RPC calls, the tool calls and the database writes are real. The model is not,
so this proves the wiring and proves nothing about how well a model would pick
between two hospitals. `partner_server.py --model` is the live path; I built
this without an API key, so I have not run it.

**"What happens if a hospital is down or slow?"**
The tool call fails and the coordinator has nothing to fall back on: no retry,
no timeout policy, no "skip this hospital and try the next". That is the first
thing I would fix, because in a real referral network a partner being down is
normal, not exceptional.

**"How do you stop two referrals taking the same slot?"**
The `UPDATE` that marks a slot held carries `AND status='open'`, so the second
writer updates zero rows and gets "slot was taken while holding" instead of a
double hold. That is tested at the store level in this repo's flow tests
indirectly; the equivalent test with an explicit double hold is in the other
repo, for bookings.

**"Holds never expire. Is that OK?"**
No, and it is the biggest gap. A held slot stays held forever, and there is no
release call. In production a hold would have a TTL, the hospital would confirm
or release it, and the coordinator would need to hear about the outcome, which
is where A2A push notifications or a polling task would come in.

**"Why two hospitals and not one?"**
Because one hospital only shows a successful call. Two shows the decision: the
first says it has nothing inside the window, and the coordinator has to go on.
That is the part of a referral that is actually about coordination.

**"What was the hardest part?"**
The card's origin has to match the origin it is fetched from, so a card that
advertises `localhost:8001` cannot be fetched from `127.0.0.1:8001`, and the
client refuses it. It cost me a confusing empty answer before I read the error
properly. The other thing: `RemoteA2aAgent` takes the full card URL while
`a2a.client.create_client` takes the base URL and appends the well-known path
itself. Two conventions for the same card.
