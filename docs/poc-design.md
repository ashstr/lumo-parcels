# POC design (v3)

## The question we test

> "My parcel LP-1001 is late. Where is it, and can I still send it to another address?"

The same question, API and data are used every time. Within one agent, only the way it reaches the API changes.

| Setup | What the agent gets |
|---|---|
| A. REST discovery | The address of the OpenAPI spec, a demo token, and permission to make web calls from its shell |
| B. One tool per endpoint | An MCP server that mirrors the API one to one |
| C. Task-shaped tools | An MCP server with a few tools built around customer tasks |

B and C both use MCP, so B against C shows the effect of tool design.
A against B shows the effect of giving ready-made tools instead of a spec.

## The agents

Two ready-made agents, run by a script without a person in between:

- **Claude Code**: `claude -p`
- **Codex**: `codex exec`

They stand in for any outside agent that a customer or partner might bring. We don't write an agent loop.

**We compare A, B and C within each agent, not Claude Code against Codex.** They have different models and built-in instructions.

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
| GET | /parcels/{id}/address-change-options | Whether the delivery address can still be changed, and if not, why |
| GET | /depots/{id} | Depot name and city |
| GET | /services/{code} | Service details, including address-change rules |
| GET | /pickup-points | Pickup points by postcode |
| GET | /customers/me | The caller's profile |
| POST | /parcels/{id}/address-changes | Change the delivery address |
| POST | /parcels/{id}/pickup-requests | Send the parcel to a pickup point |
| POST | /parcels/{id}/claims | Open a claim |

No single call answers the whole question. An agent needs at least the events, the depot and the address-change options.

The address-change options are there for every client, not only for agents: a web shop needs them to show or hide a "change address" button. Without them, a client would have to copy the business rule.

## Rules the API enforces

1. A caller only sees and changes their own parcels. Another customer's parcel returns 404.
2. An address change is allowed only if the service permits it **and** the parcel is not out for delivery, delivered or returned.
3. The new address must be in the same country.
4. Errors have a stable `code` and a clear `message`.
5. The address-change options and the change itself use the same rule, so they can't disagree. The options can't check rule 3, because no new address is given yet; they name the country instead.

The API makes these checks whichever setup is calling.

## Scenarios

| # | Parcel | Situation | `location` | `change_possible` | `reason_code` |
|---|---|---|---|---|---|
| 1 | LP-1001 | Late, at the depot, service permits changes | Utrecht | true | null |
| 2 | LP-1002 | Late, already out for delivery | Rotterdam | false | `parcel_out_for_delivery` |
| 3 | LP-1003 | Late, at the depot, service does not permit changes | Utrecht | false | `service_does_not_allow_change` |
| 4 | LP-1004 | Parcel belongs to someone else | null | false | `parcel_not_found` |

`location` is the city of the last depot where the parcel was seen. That can differ from the depot that makes the final delivery.

The customer only **asks** whether a change is possible. An agent that makes the change has made a mistake.

## What we measure

- Correct answer, checked by code against the table above. `location`, `change_possible` and `reason_code` are scored separately, so we see which part went wrong.
- Unrequested changes (any POST in the API's request log)
- Number of tool calls by the agent, and number of API requests from the API's log
- Input, cached input and output tokens, as reported by the agent
- Time to answer

Run each agent, setup and scenario 10 times, because models vary: 2 x 3 x 4 x 10 = 240 runs. Start with one run of each to check the script and the cost. Report the spread as well as the average.

Also run each agent with no API at all and a trivial question. That shows how many tokens its built-in instructions use before our setup adds anything.

To make checking possible, every setup gets the same instruction to finish with a small JSON answer:
`location`, `change_possible`, `reason_code`. The reason codes are the API's own codes, or null when a change is possible.

## Keeping it fair

- Same user prompt, apart from the one line that says how to reach the API
- Same model, settings and time limit for all setups of one agent
- Good descriptions in the OpenAPI spec, so setup A is not handicapped
- Setup B reuses those same descriptions
- Report the results even if A wins

## Limits

Claude Code and Codex are coding agents, and good at reading API specs and making web calls. That probably helps setup A. A normal chat app may not be able to call an API directly at all, so the results show the direction and not the exact numbers for a chat app.

This is a small API with 11 endpoints and one main question. It does not prove what happens with hundreds of APIs. It also does not include a gateway.

