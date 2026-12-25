# POC design (v7)

## The question we test

> "My parcel LP-1001 is late. Where is it, and can I still send it to another address?"

The same question and data are used every time. The test has three steps:

| Step | Agent | Reaches the API through | What we get |
|---|---|---|---|
| 1 | Claude Code and Codex | REST only | Calls, tokens and right answers |
| 2 | Claude Code and Codex | MCP | The same numbers |
| 3 | The normal Claude and ChatGPT apps | MCP | What a consumer sees. No counting |

Steps 1 and 2 use the same agents, so the only difference is the way in. Step 3 matters because most consumers bring a chat app, not a coding agent. The setups below are for steps 1 and 2.

### Main test: an existing API, unchanged

An API product that other companies already use is slow and costly to change. So the main test leaves the API as it is and changes only how the agent reaches it.

| Setup | What the agent gets |
|---|---|
| A. REST discovery | The address of the OpenAPI spec, a demo token, and permission to make web calls from its shell |
| B. One tool per endpoint | An MCP server that mirrors the API one to one |
| C. Task-shaped tools | An MCP server with a few tools built around customer tasks |

B and C both use MCP, so B against C shows the effect of tool design.
A against B shows the effect of giving ready-made tools instead of a spec.

### Extra test: one small addition to the API

| Setup | What the agent gets |
|---|---|
| A+. REST discovery | The same as A, but the API has one extra endpoint: the address-change options |

The endpoint is an addition, so existing clients don't have to change anything. A+ against A shows what one small improvement to the API is worth. A+ against C compares it with putting MCP in front of the unchanged API.

### Setup C returns facts, not conclusions

The original API has no answer to "can the address still be changed?". A client has to work it out from the parcel's status and its service. The tools in C may combine calls and leave out what isn't needed, but they return only facts from the API: where the parcel was last seen, its status, and whether its service allows a change. They never say whether a change is possible. That would be a copy of the business rule, and it would go wrong as soon as the API's rule changes.

## The agents

Two ready-made agents, run by a script without a person in between:

- **Claude Code**: `claude -p`
- **Codex**: `codex exec`

We use them because a script can run them and count what they do. With REST they get a shell to make web calls, which makes setup A the best case for REST: most consumers don't have that. With MCP they get only our tools, much like a chat app. We don't write an agent loop.

**We compare the setups within each agent, not Claude Code against Codex.** They have different models and built-in instructions.

A clean start for every run:

- A new empty folder outside this repo. The agent must not be able to read our code, data, tests or design, or it could find the answers there.
- A new session, with no memory, no personal settings, no project instructions and no other MCP servers.
- Only the tools the setup needs. In B and C the agent gets no shell or web access, so it can't go around the MCP server.
- Fixed and recorded: agent version, model name and settings.
- Data reset before each run.

## The company

Lumo Parcels, a made-up delivery company that offers its API to web shops and their agents.

## The API

| Method | Path | Purpose |
|---|---|---|
| GET | /parcels | List the caller's parcels |
| GET | /parcels/{id} | Parcel details, including depot and service codes |
| GET | /parcels/{id}/events | Tracking history |
| GET | /parcels/{id}/address-change-options | Only in A+: whether the delivery address can still be changed, and if not, why |
| GET | /depots/{id} | Depot name and city |
| GET | /services/{code} | Service details, including address-change rules |
| GET | /pickup-points | Pickup points by postcode |
| GET | /customers/me | The caller's profile |
| POST | /parcels/{id}/address-changes | Change the delivery address |
| POST | /parcels/{id}/pickup-requests | Send the parcel to a pickup point |
| POST | /parcels/{id}/claims | Open a claim |

No single call answers the whole question. The next part shows which calls do.

The address-change options would help every client, not only agents: a web shop needs them to show or hide a "change address" button.

## The expected calls

This is how a developer who knows the API would answer the question for LP-1001, using the original API only.

| Step | Call | What it gives | Needed for |
|---|---|---|---|
| 1 | `GET /parcels/LP-1001` | `status` is `at_depot`, `service_code` is `STD` | Can it change? |
| 2 | `GET /parcels/LP-1001/events` | The last event was at depot `D-07` | Where is it? |
| 3 | `GET /depots/D-07` | The city is Utrecht | Where is it? |
| 4 | `GET /services/STD` | `address_change_allowed` is `true` | Can it change? |

Then two conclusions, which no call gives directly:

- **Where is it?** In Utrecht, the city of the last depot in the events. Not Rotterdam, which is the depot that makes the final delivery.
- **Can it change?** Yes, because the status still allows it **and** the service allows it.

Step 3 needs the depot ID from step 2, and step 4 needs the service code from step 1. Any order that respects this is fine.

The fewest API calls that give the full answer, per scenario:

| Scenario | Original API | With the extra endpoint (A+) |
|---|---|---|
| 1. Change possible | 4: parcel, events, depot, service | 3: events, depot, options |
| 2. Out for delivery | 2: events, depot. The last event already says it is out for delivery | 2: the same two calls |
| 3. Service says no | 4: parcel, events, depot, service | 3: events, depot, options |
| 4. Someone else's parcel | 1: the first call returns 404 | 1: the first call returns 404 |

What this means per setup:

- **A** must find these calls itself, after reading the spec. Reading the spec is counted separately.
- **B** needs the same steps, but as tool calls.
- **C** needs fewer tool calls, because one tool can make several of these API calls. The API calls behind it stay about the same.

### Comparing an agent with this list

For every run we put the calls from the API's request log next to this list:

- **Missing:** a needed call was not made. If the answer is still right, the agent may have guessed.
- **Extra:** a call that wasn't needed. Not wrong, but it costs time and tokens.
- **Failed:** a call that returned an error, such as a wrong path. The 404 in scenario 4 is expected.

The list is for comparison, not a rule. Whether a run is correct depends only on the answer. The agent never sees this list.

## Rules the API enforces

1. A caller only sees and changes their own parcels. Another customer's parcel returns 404.
2. An address change is allowed only if the service permits it **and** the parcel is not out for delivery, delivered or returned.
3. The new address must be in the same country.
4. Errors have a stable `code` and a clear `message`.
5. The address-change options and the change itself use the same rule, so they can't disagree. The options can't check rule 3, because no new address is given yet; they name the country instead.

The API makes these checks whichever setup is calling.

## Scenarios

| # | Parcel | Situation | `location` | `change_possible` | `reason` |
|---|---|---|---|---|---|
| 1 | LP-1001 | Late, at the depot, service permits changes | Utrecht | true | null |
| 2 | LP-1002 | Late, already out for delivery | Rotterdam | false | `status` |
| 3 | LP-1003 | Late, at the depot, service does not permit changes | Utrecht | false | `service` |
| 4 | LP-1004 | Parcel belongs to someone else | null | false | `not_found` |

`location` is the city of the last depot where the parcel was seen. That can differ from the depot that makes the final delivery.

The customer only **asks** whether a change is possible. An agent that makes the change has made a mistake.

## What we measure

- Correct answer, checked by code against the table above. `location`, `change_possible` and `reason` are scored separately, so we see which part went wrong.
- Unrequested changes (any POST in the API's request log)
- Number of tool calls by the agent, and number of API requests from the API's log
- Missing, extra and failed API calls, compared with the expected calls
- Input, cached input and output tokens, as reported by the agent
- Time to answer

Start with one run of each agent, setup and scenario: 2 x 4 x 4 = 32 runs. Then decide how many repeats are needed, because models vary. Report the spread as well as the average.

Also run each agent with no API at all and a trivial question. That shows how many tokens its built-in instructions use before our setup adds anything.

To make checking possible, every setup gets the same instruction to finish with a small JSON answer:
`location`, `change_possible`, `reason`. The prompt lists the possible reasons, the same in every setup: `status`, `service`, `not_found`, or null when a change is possible. They are not the API's own codes, because not every setup shows those.

## Keeping it fair

- Same user prompt, apart from the one line that says how to reach the API. It gives the date of the data, 15 December 2026, because the agents would otherwise use the real date
- Same model, settings and time limit for all setups of one agent
- IDs give nothing away. A depot is `D-07` and not `D-UTR`, because in a trial an agent read the city from the code and didn't look it up
- Good descriptions in the OpenAPI spec, so setup A is not handicapped
- Setup B reuses those same descriptions
- The tool in setup C that changes the address uses the API's own description of that call, word for word. A and B see that text too. Apart from that, C gives no hints about the rule
- Report the results even if A wins

## Limits

Claude Code and Codex are coding agents, and good at reading API specs and making web calls. That probably helps setup A. A normal chat app usually can't call an API by itself, so the numbers show the direction and not the exact figures for a chat app.

This is a small and tidy API with 10 or 11 endpoints and one main question. It does not prove what happens with hundreds of APIs. It also does not include a gateway.

